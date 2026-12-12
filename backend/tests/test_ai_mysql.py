import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from secrets import token_urlsafe
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from backend import app as backend
from backend.app.config import Settings
from backend.app.models import (
    Base, Bebida, CalculoEvento, Evento, FeedbackIA, ItemListaCompra, ItemRecepcion, ItemStock,
    ItemSugerenciaIA, ListaCompra, Local, MovimientoStock, NecesidadBebida, Presentacion, RecepcionCompra,
    SesionUsuario, SugerenciaIA, Ubicacion, Usuario, UsuarioLocal,
)
from backend.app.repositories.ai import AiRepository
from backend.app.repositories.purchasing import PurchasingRepository
from backend.app.services import ai_recommendations as ai, events, inventory, purchasing
from backend.app.services.auth import AuthError, hash_token, utc_now
from test_ai_recommendations import answer
from test_auth import csrf_headers
from test_auth_mysql import ORIGIN, check_test_destination, test_engine
from test_operations import EVENT_DATA


LOGGER = logging.getLogger(__name__)
REVISION = "0005_ai_recommendations"
MODEL = "simulacion-ia-mysql"
REGRESSION_MODELS = (
    Evento, CalculoEvento, NecesidadBebida, Bebida, Presentacion, Ubicacion, ItemStock,
    MovimientoStock, ListaCompra, ItemListaCompra, RecepcionCompra, ItemRecepcion,
)
AI_MODELS = (SugerenciaIA, ItemSugerenciaIA, FeedbackIA)


def check_ai_destination(connection):
    check_test_destination(connection)
    engines = dict(connection.execute(text(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"
    )).all())
    expected = {*Base.metadata.tables, "alembic_version"}
    if len(expected) != 23 or engines != dict.fromkeys(expected, "InnoDB"):
        pytest.fail("Se requieren las 23 tablas InnoDB de BarFlow, incluidas las tres de IA.", pytrace=False)
    if connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all() != [REVISION]:
        pytest.fail(f"Se requiere exclusivamente la revisión {REVISION} en barflow_test.", pytrace=False)
    if connection.scalar(text("SELECT @@session.foreign_key_checks")) != 1:
        pytest.fail("La conexión debe comprobar las claves foráneas.", pytrace=False)


def row_counts(connection):
    return {
        table.name: connection.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }


class RecordedSession(Session):
    pass


@event.listens_for(RecordedSession, "after_flush")
def record_inserted_ids(session, _context):
    for row in session.new:
        table = row.__table__
        # Aislar también por local y por la marca sintética de las filas raíz.
        if isinstance(row, Usuario):
            scope = row.email_normalizado
        elif isinstance(row, Local):
            scope = row.nombre
        else:
            scope = row.local_id if "local_id" in table.c else row.usuario_id
        session.info["inserted"][table][row.id] = scope


def recorded_row_filter(table, identifier, scope):
    if table is Usuario.__table__:
        column = table.c.email_normalizado
    elif table is Local.__table__:
        column = table.c.nombre
    else:
        column = table.c.local_id if "local_id" in table.c else table.c.usuario_id
    return (table.c.id == identifier) & (column == scope)


def clean_and_verify(engine, committed, baseline):
    try:
        if committed:
            LOGGER.info("IDs sintéticos confirmados en MySQL: %s", {
                table.name: sorted(ids) for table, ids in committed.items()
            })
            with engine.begin() as connection:
                check_ai_destination(connection)
                for table in reversed(Base.metadata.sorted_tables):
                    for identifier, scope in committed.get(table, {}).items():
                        result = connection.execute(delete(table).where(recorded_row_filter(table, identifier, scope)))
                        if result.rowcount != 1:
                            raise AssertionError(f"Fila sintética no localizada: {table.name}/{identifier}")
        with engine.connect() as connection:
            check_ai_destination(connection)
            for table, ids in committed.items():
                if connection.scalar(select(table.c.id).where(table.c.id.in_(ids)).limit(1)) is not None:
                    raise AssertionError(f"Quedaron IDs sintéticos en {table.name}")
            final = row_counts(connection)
            if final != baseline:
                delta = {name: (baseline[name], count) for name, count in final.items() if count != baseline[name]}
                raise AssertionError(f"Recuentos iniciales y finales distintos: {delta}")
    except (AssertionError, SQLAlchemyError) as error:
        pytest.exit(f"No se pudo confirmar la limpieza de MySQL: {error}", returncode=1)


@pytest.fixture
def ai_engine(test_engine):
    with test_engine.connect() as connection:
        check_ai_destination(connection)
    return test_engine


@pytest.fixture
def reverted_db(ai_engine):
    with ai_engine.connect() as connection:
        baseline = row_counts(connection)
        connection.rollback()
        outer = connection.begin()
        try:
            yield sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
        finally:
            outer.rollback()
            clean_and_verify(ai_engine, {}, baseline)


@pytest.fixture
def committed_db(ai_engine):
    with ai_engine.connect() as connection:
        baseline = row_counts(connection)
    sessions = sessionmaker(bind=ai_engine, class_=RecordedSession)
    committed = defaultdict(dict)
    tracker_lock = Lock()

    @contextmanager
    def transaction():
        inserted = defaultdict(dict)
        with sessions(info={"inserted": inserted}) as db, db.begin():
            yield db
        with tracker_lock:
            for table, ids in inserted.items():
                committed[table].update(ids)

    try:
        yield transaction
    finally:
        clean_and_verify(ai_engine, committed, baseline)


def create_user(db, marker):
    email = f"ia-mysql-{marker}@example.com"
    user = Usuario(email=email, email_normalizado=email, password_hash="fixture-sin-login",
                   creado_en=utc_now(), actualizado_en=utc_now())
    db.add(user)
    db.flush()
    return user.id


def create_event(repo, marker, formats):
    event_id = int(events.save_event(repo, EVENT_DATA | {"nombre": marker})["id"])
    percentage = "100" if len(formats) == 1 else "50"
    events.confirm(repo, event_id, {"distribucion": [
        {"presentacion_id": format_id, "porcentaje": percentage} for format_id in formats
    ]})
    return event_id


def seed_local(db, marker, actor, *, extended=False):
    local = Local(nombre=f"IA MySQL {marker}", tipo="privado", creado_en=utc_now())
    db.add(local)
    db.flush()
    db.add(UsuarioLocal(local_id=local.id, usuario_id=actor, rol="dueno", creado_en=utc_now()))
    repo = PurchasingRepository(db, local.id)
    drinks = [
        inventory.save_drink(repo, {"nombre": name, "categoria": name, "servicio_ml": 250})
        for name in ("Agua", "Gaseosa")
    ]
    formats = [
        inventory.save_presentation(repo, {"bebida_id": drink["id"], "envase": "Botella",
                                           "volumen_ml": 500, "costo": "8.40"})["id"]
        for drink in drinks
    ]
    event_id = create_event(repo, f"Evento {marker}", formats)
    data = SimpleNamespace(
        local=local.id, actor=actor, event=event_id,
        calc=repo.calculation(event_id, 1).id, drinks=[int(drink["id"]) for drink in drinks],
    )
    if extended:
        events.adjust(repo, event_id, 1, {"ajustes": [{"presentacion_id": formats[0], "cantidad": 0}]})
        data.second_event = create_event(repo, f"Segundo evento {marker}", formats[1:])
        data.second_calc = repo.calculation(data.second_event, 1).id
        place = int(inventory.save_location(repo, {"nombre": "Barra sintética"})["id"])
        repo.add(ItemStock(local_id=local.id, presentacion_id=int(formats[0]), ubicacion_id=place, cantidad=0, minimo=0))
        purchase, _ = purchasing.create(repo, actor, {"tipo": "reposicion"}, f"{marker}-compra")
        purchasing.edit(repo, purchase.id, {"revision": 1, "items": [
            {"presentacion_id": formats[0], "cantidad_planificada": "5"}
        ]})
        purchasing.activate(repo, purchase.id, {"revision": 2})
        item, = repo.items(purchase.id)
        purchasing.mark_purchased(repo, purchase.id, item.id, actor, {})
        purchasing.receive(repo, purchase.id, actor, True, {"items": [
            {"item_lista_id": item.id, "ubicacion_id": place, "cantidad": 2}
        ]}, f"{marker}-recepcion")
    return data


def snapshot(db, locals_, models=REGRESSION_MODELS):
    return {
        model.__tablename__: db.execute(
            select(model.__table__).where(model.local_id.in_(locals_)).order_by(model.id)
        ).all()
        for model in models
    }


def generate(db, data, key, *, version=1):
    repo = AiRepository(db, data.local)
    calculation = ai.calculation_for(repo, data.event, version)
    return ai.admit(repo, calculation, data.actor, key, MODEL)


def finish(db, data, suggestion_id, result):
    repo = AiRepository(db, data.local)
    return ai.finish(repo, ai.calculation_for(repo, data.event, 1), suggestion_id, result)


def rejection(db, row, code, constraint):
    with pytest.raises((IntegrityError, OperationalError)) as failure, db.begin_nested():
        db.add(row)
        db.flush()
    original = getattr(failure.value, "orig", None)
    args = getattr(original, "args", ())
    assert isinstance(args, tuple) and len(args) >= 2, "La excepción original no incluye un código y un mensaje MySQL."
    mysql_code, message = args[:2]
    assert type(mysql_code) is int and mysql_code == code
    assert isinstance(message, str) and constraint in message


@pytest.mark.parametrize(("error_type", "code"), [(IntegrityError, 1452), (IntegrityError, 1062), (OperationalError, 3819)])
def test_constraint_rejection_accepts_matching_mysql_code(error_type, code):
    db = MagicMock()
    row = object()
    failure = error_type(None, None, Exception(code, "Violación de ck_prueba"))
    db.flush.side_effect = failure

    rejection(db, row, code, "ck_prueba")

    db.add.assert_called_once_with(row)
    db.begin_nested.return_value.__exit__.assert_called_once()
    assert db.begin_nested.return_value.__exit__.call_args.args[1] is failure


@pytest.mark.parametrize(("error_type", "original", "expected_failure"), [
    (OperationalError, Exception(1213, "ck_prueba"), AssertionError),
    (OperationalError, Exception(2013, "Conexión perdida"), AssertionError),
    (OperationalError, Exception("3819", "ck_prueba"), AssertionError),
    (OperationalError, Exception(3819, "otra_restriccion"), AssertionError),
    (OperationalError, None, AssertionError),
    (ProgrammingError, Exception(3819, "ck_prueba"), ProgrammingError),
], ids=["bloqueo", "conexion", "codigo-no-numerico", "restriccion-distinta", "sin-orig", "clase-no-permitida"])
def test_constraint_rejection_refuses_unexpected_errors(error_type, original, expected_failure):
    db = MagicMock()
    failure = error_type(None, None, original)
    db.flush.side_effect = failure

    with pytest.raises(expected_failure) as raised:
        rejection(db, object(), 3819, "ck_prueba")

    if expected_failure is error_type:
        assert raised.value is failure


def test_constraint_rejection_requires_flush_to_fail():
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        rejection(MagicMock(), object(), 3819, "ck_prueba")


def suggestion(data, **changes):
    now = utc_now()
    fields = dict(local_id=data.local, calculo_id=data.calc, solicitante_id=data.actor, version=1,
                  contrato_version=1, modelo=MODEL, estado="pendiente", clave_idempotencia="sintetica",
                  huella_solicitud="a" * 64, creado_en=now, vence_en=now + ai.LEASE)
    return SugerenciaIA(**(fields | changes))


def test_mysql_ai_foreign_keys_and_uniqueness(reverted_db):
    with reverted_db.begin() as db:
        marker = uuid4().hex
        actor = create_user(db, marker)
        local = seed_local(db, marker, actor, extended=True)
        other = seed_local(db, f"{marker}-otro", actor)
        locals_ = (local.local, other.local)
        before = snapshot(db, locals_)
        rejection(db, suggestion(local, calculo_id=other.calc), 1452, "fk_sugerencia_ia_calculo")
        row = suggestion(local)
        db.add(row)
        db.flush()
        rejection(db, suggestion(local, clave_idempotencia="diferente"), 1062, "uq_sugerencia_ia_version")
        rejection(db, suggestion(local, version=2), 1062, "uq_sugerencia_ia_clave")

        item = dict(local_id=local.local, calculo_id=local.calc, sugerencia_id=row.id,
                    bebida_id=local.drinks[0], cantidad_envases=2, justificacion="Estimación sintética.")
        # Both calculation and beverage exist, but the second calculation contains only the other beverage.
        other_calc_row = suggestion(local, calculo_id=local.second_calc, clave_idempotencia="segundo-evento")
        db.add(other_calc_row)
        db.flush()
        rejection(db, ItemSugerenciaIA(**(item | {"sugerencia_id": other_calc_row.id})),
                  1452, "fk_item_sugerencia_ia_sugerencia")
        rejection(db, ItemSugerenciaIA(**(item | {"sugerencia_id": other_calc_row.id, "calculo_id": local.second_calc})),
                  1452, "fk_item_sugerencia_ia_necesidad")
        rejection(db, ItemSugerenciaIA(**(item | {"local_id": other.local, "calculo_id": other.calc,
                                                "bebida_id": other.drinks[0]})),
                  1452, "fk_item_sugerencia_ia_sugerencia")
        db.add(ItemSugerenciaIA(**item))
        db.flush()
        rejection(db, ItemSugerenciaIA(**item), 1062, "uq_item_sugerencia_ia_bebida")
        rejection(db, FeedbackIA(local_id=other.local, sugerencia_id=row.id, usuario_id=actor,
                                 accion="aceptar", creado_en=utc_now()), 1452, "fk_feedback_ia_sugerencia")
        assert snapshot(db, locals_) == before


def test_mysql_ai_checks_and_feedback_history(reverted_db):
    with reverted_db.begin() as db:
        marker = uuid4().hex
        data = seed_local(db, marker, create_user(db, marker), extended=True)
        before = snapshot(db, (data.local,))
        rejection(db, suggestion(data, version=0), 3819, "ck_sugerencia_ia_version")
        for changes in ({"estado": "invalido"}, {"finalizado_en": utc_now()}, {"estado": "lista"},
                        {"estado": "fallback", "finalizado_en": utc_now()}):
            rejection(db, suggestion(data, **changes), 3819, "ck_sugerencia_ia_estado")
        row, job, _ = generate(db, data, "historial")
        finish(db, data, row.id, ai.run_provider(SimpleNamespace(recommend=answer), job))
        assert row.estado == "lista"
        fields = dict(local_id=data.local, sugerencia_id=row.id, usuario_id=data.actor, creado_en=utc_now())
        for action, adjustments in (("invalida", None), ("ajustar", None), ("aceptar", [])):
            rejection(db, FeedbackIA(**fields, accion=action, ajustes=adjustments), 3819, "ck_feedback_ia_accion")
        repo = AiRepository(db, data.local)
        calculation = ai.calculation_for(repo, data.event, 1)
        adjustment = {"bebida_id": str(data.drinks[0]), "cantidad_envases": 0}
        for feedback in ({"accion": "aceptar"}, {"accion": "rechazar"}, {"accion": "ajustar", "ajustes": [adjustment]}):
            ai.record_feedback(repo, calculation, row.id, data.actor, feedback)
        db.expire_all()
        history = repo.feedback(row.id)
        assert [record.accion for record in history] == ["aceptar", "rechazar", "ajustar"]
        assert [record.ajustes for record in history] == [None, None, [adjustment]]
        assert snapshot(db, (data.local,)) == before


@pytest.mark.parametrize("same_key", [True, False], ids=["misma-clave", "distinta-clave"])
def test_mysql_ai_concurrent_admission(committed_db, monkeypatch, same_key):
    now = utc_now()
    monkeypatch.setattr(ai, "utc_now", lambda: now)
    with committed_db() as db:
        marker = uuid4().hex
        data = seed_local(db, marker, create_user(db, marker))
        before = snapshot(db, (data.local,))
    start = Barrier(2, timeout=10)

    def request_admission(key):
        try:
            with committed_db() as db:
                connection_id = db.scalar(text("SELECT CONNECTION_ID()"))
                # Force both transactions to read before either takes the local lock.
                assert db.scalar(select(SugerenciaIA.id).where(SugerenciaIA.local_id == data.local)) is None
                start.wait()
                row, job, created = generate(db, data, key)
                return connection_id, row.id, created, job is not None
        except AuthError as error:
            return connection_id, None, error.status, False

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(request_admission, "concurrente")
        second = executor.submit(request_admission, "concurrente" if same_key else "otra-clave")
        results = [future.result(timeout=20) for future in (first, second)]

    assert results[0][0] != results[1][0]
    with committed_db() as db:
        row, = db.scalars(select(SugerenciaIA).where(SugerenciaIA.local_id == data.local))
        outcomes = {(identifier, created, job) for _, identifier, created, job in results}
        expected = (row.id, False, False) if same_key else (None, 409, False)
        assert outcomes == {(row.id, True, True), expected}
        assert row.version == 1 and row.estado == "pendiente"
        assert snapshot(db, (data.local,)) == before


def test_mysql_ai_idempotency_conflict_and_quota(reverted_db, monkeypatch):
    now = [utc_now()]
    monkeypatch.setattr(ai, "utc_now", lambda: now[0])
    with reverted_db.begin() as db:
        marker = uuid4().hex
        data = seed_local(db, marker, create_user(db, marker), extended=True)
        before = snapshot(db, (data.local,))
        ids = []
        for index in range(3):
            row, _, created = generate(db, data, f"cuota-{index}")
            assert created and row.version == index + 1
            ids.append(row.id)
            assert finish(db, data, row.id, "timeout").estado == "fallback"
            db.flush()
        replay, job, created = generate(db, data, "cuota-0")
        assert replay.id == ids[0] and job is None and not created
        with pytest.raises(AuthError) as conflict:
            generate(db, data, "cuota-0", version=2)
        assert conflict.value.status == 409
        with pytest.raises(AuthError) as limited:
            generate(db, data, "cuota-3")
        assert limited.value.status == 429 and limited.value.retry_after == 600
        assert db.scalars(select(SugerenciaIA.id).where(SugerenciaIA.local_id == data.local)
                          .order_by(SugerenciaIA.id)).all() == ids
        now[0] += timedelta(minutes=10)
        fresh, _, created = generate(db, data, "cuota-3")
        assert fresh.version == 4 and created
        assert snapshot(db, (data.local,)) == before


def test_mysql_ai_expiration_late_response_and_terminal_result(reverted_db, monkeypatch):
    now = [utc_now()]
    monkeypatch.setattr(ai, "utc_now", lambda: now[0])
    with reverted_db.begin() as db:
        marker = uuid4().hex
        data = seed_local(db, marker, create_user(db, marker))
        before = snapshot(db, (data.local,))
        old, old_job, _ = generate(db, data, "vencida")
        now[0] += ai.LEASE
        new, new_job, created = generate(db, data, "vigente")
        assert created and new.version == 2
        assert (old.estado, old.motivo_fallback, old.finalizado_en) == ("fallback", "intento_vencido", now[0])
        db.flush()
        old_answer = ai.run_provider(SimpleNamespace(recommend=answer), old_job)
        assert finish(db, data, old.id, old_answer).estado == "fallback"
        repo = AiRepository(db, data.local)
        assert repo.items(old.id) == []
        new_answer = ai.run_provider(SimpleNamespace(recommend=answer), new_job)
        assert finish(db, data, new.id, new_answer).estado == "lista"
        db.flush()
        terminal = snapshot(db, (data.local,), AI_MODELS)
        now[0] += ai.LEASE
        assert finish(db, data, new.id, "timeout").estado == "lista"
        replay, job, created = generate(db, data, "vencida")
        assert replay.id == old.id and job is None and not created
        assert snapshot(db, (data.local,), AI_MODELS) == terminal
        assert snapshot(db, (data.local,)) == before


def test_mysql_ai_finish_rolls_back_after_first_item(committed_db, monkeypatch):
    now = utc_now()
    monkeypatch.setattr(ai, "utc_now", lambda: now)
    with committed_db() as db:
        marker = uuid4().hex
        data = seed_local(db, marker, create_user(db, marker), extended=True)
        before = snapshot(db, (data.local,))
        row, job, _ = generate(db, data, "reserva")
        identifier = row.id
        reservation = snapshot(db, (data.local,), AI_MODELS)
    outcome = ai.run_provider(SimpleNamespace(recommend=answer), job)

    class FailedFinish(Exception):
        pass

    add = AiRepository.add

    def fail_after_insert(repo, row):
        stored = add(repo, row)
        if isinstance(stored, ItemSugerenciaIA):
            assert repo.db.scalar(select(ItemSugerenciaIA.id).where(ItemSugerenciaIA.id == stored.id)) == stored.id
            raise FailedFinish
        return stored

    with monkeypatch.context() as patch:
        patch.setattr(AiRepository, "add", fail_after_insert)
        with pytest.raises(FailedFinish), committed_db() as db:
            finish(db, data, identifier, outcome)

    with committed_db() as db:
        assert snapshot(db, (data.local,), AI_MODELS) == reservation
        assert snapshot(db, (data.local,)) == before
        row = finish(db, data, identifier, outcome)
        assert row.estado == "lista"
    with committed_db() as db:
        repo = AiRepository(db, data.local)
        assert {item.bebida_id for item in repo.items(identifier)} == set(data.drinks)
        assert snapshot(db, (data.local,)) == before


def client_for(app, token):
    browser = app.test_client()
    browser.set_cookie("barflow_session", token, domain="127.0.0.1")
    return browser


def ai_url(data, *, event_id=None, version=1):
    target_event = data.event if event_id is None else event_id
    return f"/api/locals/{data.local}/events/{target_event}/calculations/{version}/ai-suggestions"


def test_mysql_ai_flask_permissions_scope_csrf_and_regressions(reverted_db, monkeypatch):
    monkeypatch.setattr(backend, "load_settings", lambda: Settings(None, False, 5000))
    app = backend.create_app()
    app.config.update(TESTING=True, SERVER_NAME="127.0.0.1:5173", AUTH_ORIGIN=ORIGIN)
    app.extensions["auth_sessions"] = reverted_db
    contexts = []

    def recommend(context):
        contexts.append(context)
        return answer(context)

    app.extensions["ai_provider"] = SimpleNamespace(model=MODEL, recommend=recommend)
    with reverted_db.begin() as db:
        marker = uuid4().hex
        owner, employee, outsider = [create_user(db, f"{marker}-{role}") for role in ("owner", "employee", "outsider")]
        local = seed_local(db, marker, owner, extended=True)
        other = seed_local(db, f"{marker}-otro", owner)
        now = utc_now()
        db.add(UsuarioLocal(local_id=local.local, usuario_id=employee, rol="encargado", creado_en=now))
        tokens = [token_urlsafe(32) for _ in range(3)]
        for actor, token in zip((owner, employee, outsider), tokens, strict=True):
            db.add(SesionUsuario(usuario_id=actor, token_hash=hash_token(token), creado_en=now,
                                 ultimo_acceso_en=now, vence_en=now + timedelta(hours=1)))
        locals_ = (local.local, other.local)
        before = snapshot(db, locals_)

    owner_browser, employee_browser, outsider_browser = [client_for(app, token) for token in tokens]
    path = ai_url(local)
    assert app.test_client().get(path).status_code == 401
    for browser, status in ((employee_browser, 403), (outsider_browser, 404)):
        assert browser.get(path).status_code == status
        assert browser.post(path, json={}, headers=csrf_headers(browser) | {
            "Idempotency-Key": "denegada"
        }).status_code == status
    assert owner_browser.post(path, json={}, headers={"Origin": ORIGIN, "Idempotency-Key": "sin-csrf"}).status_code == 403
    assert contexts == []

    headers = csrf_headers(owner_browser)
    response = owner_browser.post(path, json={}, headers=headers | {"Idempotency-Key": "generacion-http"})
    assert response.status_code == 201
    result = response.json["sugerencia"]
    assert result["origen"] == "gemini" and result["calculo_version"] == 1
    assert len(result["recomendaciones"]) == 2
    identifier = result["id"]
    assert len(contexts) == 1
    assert owner_browser.get(path).json["sugerencias"][0]["id"] == identifier
    assert owner_browser.get(f"{path}/{identifier}").status_code == 200
    assert owner_browser.get(ai_url(local, event_id=other.event)).status_code == 404

    for invalid_path in (ai_url(local, version=2), ai_url(local, event_id=local.second_event), ai_url(other)):
        assert owner_browser.get(invalid_path).json["sugerencias"] == []
        invalid_detail = f"{invalid_path}/{identifier}"
        assert owner_browser.get(invalid_detail).status_code == 404
        assert owner_browser.post(f"{invalid_detail}/feedback", json={"accion": "aceptar"},
                                  headers=headers).status_code == 404
    feedback_url = f"{path}/{identifier}/feedback"
    assert employee_browser.post(feedback_url, json={"accion": "aceptar"},
                                 headers=csrf_headers(employee_browser)).status_code == 403
    assert owner_browser.post(feedback_url, json={"accion": "aceptar"},
                              headers={"Origin": ORIGIN}).status_code == 403
    assert owner_browser.post(feedback_url, json={"accion": "aceptar"}, headers=headers).status_code == 201
    history = owner_browser.get(f"{path}/{identifier}").json["sugerencia"]["feedback"]
    assert [entry["accion"] for entry in history] == ["aceptar"]
    with reverted_db() as db:
        assert all(before.values())
        assert snapshot(db, locals_) == before
