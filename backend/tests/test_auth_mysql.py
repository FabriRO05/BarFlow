import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend import app as backend
from backend.app.config import Settings
from backend.app.database import create_database_engine
from backend.app.models import InvitacionEmpleado, Local, SesionUsuario, Usuario, UsuarioLocal
from backend.app.repositories.auth import AuthRepository
from backend.app.services.auth import hash_token, utc_now

ORIGIN = "http://127.0.0.1:5173"
EXPECTED_TABLES = ("usuario", "local", "usuario_local", "invitacion_empleado", "sesion_usuario")


@pytest.fixture
def test_engine():
    if os.environ.get("BARFLOW_RUN_MYSQL_INTEGRATION") != "1":
        pytest.skip("La integración MySQL requiere BARFLOW_RUN_MYSQL_INTEGRATION=1.")
    password = os.environ.get("BARFLOW_TEST_DB_PASSWORD")
    if not password:
        pytest.skip("No hay una credencial de integración exclusiva para barflow_test.")
    url = URL.create(
        "mysql+pymysql", username="barflow_app_test", password=password,
        host="127.0.0.1", port=3307, database="barflow_test",
    )
    engine = create_database_engine(url)
    if engine is None:
        pytest.fail("No se pudo crear el motor exclusivo de barflow_test.", pytrace=False)
    try:
        yield engine
    finally:
        engine.dispose()


def check_test_destination(connection):
    url = connection.engine.url
    if (url.host, url.port, url.database, url.username) != (
        "127.0.0.1", 3307, "barflow_test", "barflow_app_test"
    ):
        pytest.fail("El destino configurado no coincide con barflow_test.", pytrace=False)
    database, port, account, autocommit = connection.execute(
        text("SELECT DATABASE(), @@port, CURRENT_USER(), @@autocommit")
    ).one()
    if (database, port, account.split("@", 1)[0], autocommit) != ("barflow_test", 3307, "barflow_app_test", 0):
        pytest.fail("El servidor no confirmó la base, el puerto, la cuenta y la transacción esperados.", pytrace=False)
    engines = dict(connection.execute(text(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN "
        "('usuario', 'local', 'usuario_local', 'invitacion_empleado', 'sesion_usuario')"
    )).all())
    if engines != dict.fromkeys(EXPECTED_TABLES, "InnoDB"):
        pytest.fail("Faltan tablas de autenticación o alguna no usa InnoDB.", pytrace=False)


def verify_no_residue(connection, emails, local_name, user_ids, local_id, invitation_ids):
    check_test_destination(connection)
    checks = {
        "usuario": select(Usuario.id).where(Usuario.email_normalizado.in_(emails)),
        "local": select(Local.id).where(Local.nombre == local_name),
        "sesion_usuario": select(SesionUsuario.id).where(SesionUsuario.usuario_id.in_(user_ids)),
        "usuario_local": select(UsuarioLocal.id).where(
            UsuarioLocal.usuario_id.in_(user_ids) | (UsuarioLocal.local_id == local_id)
        ),
        "invitacion_empleado": select(InvitacionEmpleado.id).where(
            InvitacionEmpleado.id.in_(invitation_ids)
            | InvitacionEmpleado.creado_por_usuario_id.in_(user_ids)
            | (InvitacionEmpleado.local_id == local_id)
        ),
    }
    residual = [table for table, query in checks.items() if connection.scalar(query.limit(1)) is not None]
    if residual:
        pytest.exit("El rollback dejó filas de prueba en " + ", ".join(residual) + ". Se detuvo la ejecución.", 1)


def test_auth_flow_on_mysql_with_rollback(test_engine, monkeypatch):
    monkeypatch.setattr(backend, "load_settings", lambda: Settings(None, False, 5000))
    app = backend.create_app()
    app.config.update(TESTING=True, SERVER_NAME="127.0.0.1:5173", AUTH_ORIGIN=ORIGIN)
    email = f"barflow-{uuid4().hex}@example.com"
    employee_email = f"barflow-{uuid4().hex}@example.com"
    name = f"BarFlow test {uuid4().hex}"
    password = f"Frase de prueba {uuid4().hex}"
    created_id = None
    user_id = None
    session_digest = None
    employee_id = None
    invitation_ids = []

    try:
        with test_engine.connect() as connection:
            check_test_destination(connection)
            connection.rollback()
            outer = connection.begin()
            app.extensions["auth_sessions"] = sessionmaker(
                bind=connection, join_transaction_mode="create_savepoint"
            )
            try:
                client = app.test_client()

                def post(path, data=None, *, browser=client):
                    csrf = browser.get("/api/csrf").json["csrfToken"]
                    return browser.post(path, json=data, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})

                assert post("/api/auth/register", {"email": email, "password": password}).status_code == 202
                user_id = connection.execute(
                    select(Usuario.id).where(Usuario.email_normalizado == email)
                ).scalar_one()
                login = post("/api/auth/login", {"email": email, "password": password})
                assert login.status_code == 200
                assert int(login.json["user"]["id"]) == user_id
                session_cookie = client.get_cookie("barflow_session", domain="127.0.0.1")
                assert session_cookie is not None
                session_digest = hash_token(session_cookie.value)
                assert client.get("/api/auth/session").status_code == 200
                created = post("/api/locals", {"nombre": name, "tipo": "privado"})
                assert created.status_code == 201
                created_id = int(created.json["local"]["id"])
                assert connection.execute(
                    select(UsuarioLocal.rol).where(
                        UsuarioLocal.local_id == created_id, UsuarioLocal.usuario_id == user_id
                    )
                ).scalar_one() == "dueno"
                assert client.get(f"/api/locals/{created_id}").json["local"]["rol"] == "dueno"
                assert client.get("/api/locals").json["locals"] == [created.json["local"]]

                employee = app.test_client()
                credentials = {"email": employee_email, "password": password}
                assert post("/api/auth/register", credentials, browser=employee).status_code == 202
                employee_id = connection.scalar(select(Usuario.id).where(Usuario.email == employee_email))
                assert post("/api/auth/login", credentials, browser=employee).status_code == 200
                collection = f"/api/locals/{created_id}/invitations"

                def issue():
                    issued = post(collection)
                    assert issued.status_code == 201
                    invitation_id = int(issued.json["invitation"]["id"])
                    invitation_ids.append(invitation_id)
                    return invitation_id, {"token": issued.json["enlace"].split("#invitacion=", 1)[1]}

                def invitation_usage(invitation_id):
                    return connection.execute(
                        select(InvitacionEmpleado.usado_por_usuario_id, InvitacionEmpleado.usado_en).where(
                            InvitacionEmpleado.id == invitation_id
                        )
                    ).one()

                def assert_unavailable(invitation_id, payload):
                    for action in ("preview", "accept"):
                        rejected = post(f"/api/invitations/{action}", payload, browser=employee)
                        assert rejected.status_code == 404
                        assert rejected.json == {"error": "Invitación no disponible."}
                    assert invitation_usage(invitation_id) == (None, None)

                invitation_id, payload = issue()
                assert connection.scalar(select(InvitacionEmpleado.token_hash).where(
                    InvitacionEmpleado.id == invitation_id
                )) == hash_token(payload["token"])
                assert post("/api/invitations/preview", payload, browser=employee).status_code == 200
                membership = select(UsuarioLocal.rol).where(
                    UsuarioLocal.local_id == created_id, UsuarioLocal.usuario_id == employee_id
                )
                assert post("/api/invitations/accept", payload).status_code == 409
                assert invitation_usage(invitation_id) == (None, None)

                before_failure = []

                def fail_after_flush(repo, _):
                    repo.db.flush()
                    before_failure.append((invitation_usage(invitation_id), connection.scalar(membership)))
                    raise RuntimeError("Fallo simulado antes de confirmar la aceptación.")

                with monkeypatch.context() as patch:
                    patch.setattr(AuthRepository, "local_by_id", fail_after_flush)
                    assert post("/api/invitations/accept", payload, browser=employee).status_code == 500
                [((attempted_user, attempted_at), attempted_role)] = before_failure
                assert (attempted_user, attempted_role) == (employee_id, "encargado") and attempted_at is not None
                assert invitation_usage(invitation_id) == (None, None)
                assert connection.scalar(membership) is None
                assert post("/api/invitations/accept", payload, browser=employee).status_code == 201
                used_by, used_at = invitation_usage(invitation_id)
                assert used_by == employee_id and used_at is not None
                assert connection.scalar(membership) == "encargado"
                assert post("/api/invitations/accept", payload, browser=employee).status_code == 404
                assert employee.get(collection).status_code == 403
                assert client.get(collection).json["invitations"][0]["estado"] == "utilizada"

                pending_id, pending_payload = issue()
                assert post("/api/invitations/accept", pending_payload, browser=employee).status_code == 409
                assert invitation_usage(pending_id) == (None, None)
                assert client.get(collection).json["invitations"][0]["estado"] == "pendiente"
                assert connection.scalar(membership) == "encargado"
                revoked = post(f"{collection}/{pending_id}/revoke")
                assert revoked.status_code == 200
                assert revoked.json["invitation"]["estado"] == "revocada"
                assert_unavailable(pending_id, pending_payload)

                expired_id, expired_payload = issue()
                # Envejecer solo esta invitación de prueba mantiene vigentes las sesiones.
                past = utc_now() - timedelta(seconds=1)
                aged = connection.execute(
                    update(InvitacionEmpleado)
                    .where(InvitacionEmpleado.id == expired_id, InvitacionEmpleado.local_id == created_id)
                    .values(creado_en=past - timedelta(hours=48), vence_en=past)
                )
                assert aged.rowcount == 1
                assert client.get(collection).json["invitations"][0]["estado"] == "vencida"
                assert_unavailable(expired_id, expired_payload)

                assert post("/api/auth/logout").status_code == 204
                assert connection.execute(
                    select(SesionUsuario.revocado_en).where(
                        SesionUsuario.token_hash == session_digest, SesionUsuario.usuario_id == user_id
                    )
                ).scalar_one() is not None
                client.set_cookie("barflow_session", session_cookie.value, domain="127.0.0.1")
                assert client.get("/api/auth/session").status_code == 401
            finally:
                transaction_was_active = outer.is_active
                try:
                    if transaction_was_active:
                        outer.rollback()
                    # Mientras la primera conexión sigue reservada, el pool entrega otra conexión física.
                    with test_engine.connect() as verification:
                        verify_no_residue(
                            verification, (email, employee_email), name,
                            [identifier for identifier in (user_id, employee_id) if identifier is not None],
                            created_id, invitation_ids,
                        )
                except SQLAlchemyError:
                    pytest.exit("No se pudo confirmar el rollback de barflow_test. Se detuvo la ejecución.", 1)
                if not transaction_was_active:
                    pytest.exit("La transacción externa de barflow_test dejó de estar activa. Se detuvo la ejecución.", 1)
    except SQLAlchemyError:
        pytest.fail("La conexión o transacción aislada de barflow_test no se pudo verificar.", pytrace=False)
