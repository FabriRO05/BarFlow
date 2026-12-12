import os
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend import app as backend
from backend.app.config import Settings
from backend.app.database import create_database_engine
from backend.app.models import Local, SesionUsuario, Usuario, UsuarioLocal
from backend.app.services.auth import hash_token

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
    try:
        yield engine
    finally:
        engine.dispose()


def check_test_destination(connection):
    url = connection.engine.url
    assert (url.host, url.port, url.database, url.username) == (
        "127.0.0.1", 3307, "barflow_test", "barflow_app_test"
    )
    database, port, account, autocommit = connection.execute(
        text("SELECT DATABASE(), @@port, CURRENT_USER(), @@autocommit")
    ).one()
    assert database == "barflow_test" and port == 3307 and account.split("@", 1)[0] == "barflow_app_test"
    assert autocommit == 0, "La integración requiere una conexión transaccional."
    engines = dict(connection.execute(text(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN "
        "('usuario', 'local', 'usuario_local', 'invitacion_empleado', 'sesion_usuario')"
    )).all())
    assert engines == dict.fromkeys(EXPECTED_TABLES, "InnoDB")


def test_auth_flow_on_mysql_with_rollback(test_engine, monkeypatch):
    monkeypatch.setattr(backend, "load_settings", lambda: Settings(None, False, 5000))
    app = backend.create_app()
    app.config.update(TESTING=True, SERVER_NAME="127.0.0.1:5173", AUTH_ORIGIN=ORIGIN)
    email = f"barflow-{uuid4().hex}@example.com"
    name = f"BarFlow test {uuid4().hex}"
    password = f"Frase de prueba {uuid4().hex}"
    created_id = None
    user_id = None
    session_digest = None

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

                def post(path, data=None):
                    csrf = client.get("/api/csrf").json["csrfToken"]
                    return client.post(path, json=data, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})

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
                assert post("/api/auth/logout").status_code == 204
                assert connection.execute(
                    select(SesionUsuario.revocado_en).where(
                        SesionUsuario.token_hash == session_digest, SesionUsuario.usuario_id == user_id
                    )
                ).scalar_one() is not None
                client.set_cookie("barflow_session", session_cookie.value, domain="127.0.0.1")
                assert client.get("/api/auth/session").status_code == 401
            finally:
                outer.rollback()
                assert connection.scalar(select(Usuario.id).where(Usuario.email_normalizado == email)) is None
                assert connection.scalar(select(Local.id).where(Local.nombre == name)) is None
                if user_id is not None:
                    assert connection.scalar(select(SesionUsuario.id).where(SesionUsuario.usuario_id == user_id)) is None
                    assert connection.scalar(select(UsuarioLocal.id).where(UsuarioLocal.usuario_id == user_id)) is None
                if session_digest is not None:
                    assert connection.scalar(
                        select(SesionUsuario.id).where(SesionUsuario.token_hash == session_digest)
                    ) is None
                if created_id is not None:
                    assert connection.scalar(select(UsuarioLocal.id).where(UsuarioLocal.local_id == created_id)) is None
    except SQLAlchemyError:
        pytest.fail("La conexión o transacción aislada de barflow_test no se pudo verificar.", pytrace=False)
