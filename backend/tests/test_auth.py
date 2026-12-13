from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import Mock

import pymysql
import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from backend.app import create_app
from backend.app import config
from backend.app.controllers import auth as controller
from backend.app.models import Local, SesionUsuario, Usuario, UsuarioLocal
from backend.app.repositories.auth import AuthRepository
from backend.app.services import auth
from backend.app.services import auth_limits

ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "frase de prueba para autenticación"
EMAIL = "ana+barra@example.com"
NOW = datetime(2026, 12, 11, 12)


@pytest.fixture(autouse=True)
def forbid_database(monkeypatch):
    denied = Mock(side_effect=AssertionError("Se intentó una conexión real."))
    monkeypatch.setattr(Engine, "connect", denied)
    monkeypatch.setattr(pymysql, "connect", denied)
    yield
    denied.assert_not_called()


@pytest.fixture
def client_and_repo(monkeypatch):
    monkeypatch.setattr(config, "dotenv_values", lambda *args, **kwargs: {})
    for name in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(auth, "utc_now", lambda: NOW)
    app = create_app()
    app.config.update(TESTING=True, SERVER_NAME="127.0.0.1:5173", AUTH_ORIGIN=ORIGIN, AUTH_CSRF_KEY=None)
    repository = Mock(spec=AuthRepository)
    repository.session_for_update.return_value = None

    @contextmanager
    def begin():
        yield object()

    app.extensions["auth_sessions"] = Mock(begin=begin)
    monkeypatch.setattr(controller, "AuthRepository", Mock(return_value=repository))
    return app.test_client(), repository


def csrf_headers(client, origin=ORIGIN):
    token = client.get("/api/csrf", base_url=origin).json["csrfToken"]
    return {"Origin": origin, "X-CSRF-Token": token}


def session_fixture(client, repo, **overrides):
    token = "A" * 43
    now = NOW - timedelta(minutes=1)
    values = {
        "usuario_id": 4, "creado_en": now, "ultimo_acceso_en": now,
        "vence_en": now + auth.SESSION_LIFETIME, "token_hash": auth.hash_token(token),
    }
    session = SesionUsuario(**(values | overrides))
    repo.session_for_update.return_value = session
    repo.user_by_id.return_value = Usuario(id=4, email=EMAIL)
    client.set_cookie("barflow_session", token, domain="127.0.0.1")
    return session


@pytest.mark.parametrize("password_length", [8, 15, 128])
def test_register_normalizes_email_and_hashes_password(client_and_repo, password_length):
    client, repo = client_and_repo
    password = " Ñ" + "x" * (password_length - 3) + " "
    response = client.post("/api/auth/register", headers=csrf_headers(client), json={
        "email": "  AÑA+Bar.Ra@example.com  ", "password": password,
    })
    user = repo.add_user.call_args.args[0]
    assert response.status_code == 202
    assert user.email == "AÑA+Bar.Ra@example.com"
    assert user.email_normalizado == "aña+bar.ra@example.com"
    assert user.password_hash.startswith("$argon2id$")
    assert auth.PASSWORD_HASHER.verify(user.password_hash, password)
    assert auth.normalize_email("A\u0303na+Extra@example.com")[1] == "ãna+extra@example.com"


def test_register_handles_concurrent_duplicate(client_and_repo):
    client, repo = client_and_repo
    data = {"email": EMAIL, "password": PASSWORD}
    headers = csrf_headers(client)
    created = client.post("/api/auth/register", headers=headers, json=data)
    repo.add_user.side_effect = IntegrityError(None, None, pymysql.err.IntegrityError(1062, "simulado"))
    duplicate = client.post("/api/auth/register", headers=headers, json=data)
    assert created.status_code == duplicate.status_code == 202
    assert created.get_data() == duplicate.get_data()


@pytest.mark.parametrize(
    ("action", "attempts", "method", "accepted_status"),
    [("register", 3, "hash", 202), ("login", 5, "verify", 401)],
)
def test_auth_requests_are_limited_before_argon2_and_recover(
    client_and_repo, monkeypatch, action, attempts, method, accepted_status
):
    client, repo = client_and_repo
    repo.user_by_email.return_value = None
    now = 600.0
    monkeypatch.setattr(auth_limits, "monotonic", lambda: now)
    hasher = Mock(wraps=auth.PASSWORD_HASHER)
    monkeypatch.setattr(auth, "PASSWORD_HASHER", hasher)
    headers = csrf_headers(client)

    def post(number):
        return client.post(
            f"/api/auth/{action}",
            headers=headers | {"X-Forwarded-For": f"192.0.2.{number + 1}"},
            json={"email": f"cuenta-{number}@example.com", "password": PASSWORD},
        )

    for number in range(attempts):
        assert post(number).status_code == accepted_status
    blocked = post(attempts)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "60"
    assert getattr(hasher, method).call_count == attempts

    now += 59.5
    blocked = post(attempts + 1)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "1"
    assert getattr(hasher, method).call_count == attempts

    now += 0.5
    assert post(attempts + 2).status_code == accepted_status
    assert getattr(hasher, method).call_count == attempts + 1


def test_process_limit_covers_distinct_sources_and_does_not_block_login(monkeypatch):
    now = 100.0
    monkeypatch.setattr(auth_limits, "monotonic", lambda: now)
    limiter = auth_limits.AuthLimiter()
    for number in range(1, 31):
        assert limiter.retry_after("register", f"192.0.2.{number}") is None
    assert limiter.retry_after("register", "192.0.2.31") == 60
    assert limiter.retry_after("login", "192.0.2.31") is None
    now += 60
    assert limiter.retry_after("register", "192.0.2.31") is None


def test_registration_savepoint_rolls_back_duplicate_without_aborting_outer_transaction():
    database = Mock()
    outcomes = []

    @contextmanager
    def savepoint():
        try:
            yield
        except IntegrityError:
            outcomes.append("rollback")
            raise

    database.begin_nested = savepoint
    database.flush.side_effect = IntegrityError(None, None, pymysql.err.IntegrityError(1062, "simulado"))
    auth.register(AuthRepository(database), {"email": EMAIL, "password": PASSWORD})
    assert outcomes == ["rollback"]
    database.rollback.assert_not_called()


@pytest.mark.parametrize(("email", "password", "message"), [
    ("incorrecto", PASSWORD, "Ingresá un correo válido."),
    (EMAIL, "x" * 7, "La contraseña debe tener entre 8 y 128 caracteres."),
    (EMAIL, "x" * 129, "La contraseña debe tener entre 8 y 128 caracteres."),
])
def test_register_rejects_invalid_input(client_and_repo, email, password, message):
    client, repo = client_and_repo
    response = client.post("/api/auth/register", headers=csrf_headers(client), json={
        "email": email, "password": password,
    })
    assert response.status_code == 400
    assert response.json == {"error": message}
    repo.add_user.assert_not_called()


def test_login_rotates_csrf_and_logout_revokes_session(client_and_repo):
    client, repo = client_and_repo
    credentials = {"email": EMAIL, "password": "Clave123"}
    anonymous = csrf_headers(client)
    registration = client.post("/api/auth/register", headers=anonymous, json=credentials)
    assert registration.status_code == 202
    registered_user = repo.add_user.call_args.args[0]
    registered_user.id = 4
    repo.user_by_email.return_value = registered_user

    invalid = client.post("/api/auth/login", headers=anonymous, json={"email": EMAIL, "password": "incorrecta"})
    assert invalid.status_code == 401
    repo.add_session.assert_not_called()

    login = client.post("/api/auth/login", headers=anonymous, json=credentials)
    assert login.status_code == 200
    assert login.json == {"user": {"id": "4", "email": EMAIL}}
    cookies = login.headers.getlist("Set-Cookie")
    assert any("HttpOnly; Path=/; SameSite=Lax" in cookie for cookie in cookies)
    assert all("Secure" not in cookie for cookie in cookies)
    session = repo.add_session.call_args.args[0]
    cookie = client.get_cookie("barflow_session", domain="127.0.0.1").value
    assert session.token_hash == auth.hash_token(cookie)
    assert session.vence_en == NOW + timedelta(hours=12)

    repo.session_for_update.return_value = session
    assert client.post("/api/auth/logout", headers=anonymous).status_code == 403
    authorized = csrf_headers(client)
    assert client.post("/api/auth/logout", headers=authorized).status_code == 204
    assert session.revocado_en == NOW
    assert client.get_cookie("barflow_session", domain="127.0.0.1") is None
    client.set_cookie("barflow_session", cookie, domain="127.0.0.1")
    assert client.get("/api/auth/session").status_code == 401
    assert csrf_headers(client)["X-CSRF-Token"] != authorized["X-CSRF-Token"]


@pytest.mark.parametrize("mode", ["missing", "idle", "absolute"])
def test_session_is_required_and_both_limits_are_enforced(client_and_repo, mode):
    client, repo = client_and_repo
    if mode == "idle":
        session_fixture(client, repo, ultimo_acceso_en=NOW - timedelta(minutes=30))
    elif mode == "absolute":
        session_fixture(client, repo, vence_en=NOW)
    assert client.get("/api/auth/session").status_code == 401


def test_valid_activity_never_extends_absolute_expiry(client_and_repo):
    client, repo = client_and_repo
    session = session_fixture(client, repo)
    absolute = session.vence_en
    previous = session.ultimo_acceso_en
    assert client.options("/api/locals").status_code == 200
    assert client.get("/health").status_code == 503
    assert client.get("/api/locals/8", headers={"Origin": "https://example.org"}).status_code == 403
    repo.memberships.return_value = []
    assert client.get("/api/locals/8").status_code == 404
    assert session.ultimo_acceso_en == previous
    assert client.get("/api/auth/session").status_code == 200
    assert session.ultimo_acceso_en == NOW
    assert session.vence_en == absolute


@pytest.mark.parametrize("path", ["/api/auth/register", "/api/auth/login", "/api/auth/logout", "/api/locals"])
def test_mutations_reject_missing_and_invalid_csrf(client_and_repo, path):
    client, repo = client_and_repo
    if path.endswith(("logout", "locals")):
        session_fixture(client, repo)
    headers = csrf_headers(client)
    headers.pop("X-CSRF-Token")
    assert client.post(path, headers=headers, json={}).status_code == 403
    headers["X-CSRF-Token"] = "0" * 64
    assert client.post(path, headers=headers, json={}).status_code == 403
    repo.add_user.assert_not_called()
    repo.add_session.assert_not_called()
    repo.add_local_with_owner.assert_not_called()


def test_create_local_requires_an_authenticated_session(client_and_repo):
    client, repo = client_and_repo
    response = client.post("/api/locals", headers=csrf_headers(client), json={"nombre": "Bar", "tipo": "establecimiento"})
    assert response.status_code == 401
    repo.add_local_with_owner.assert_not_called()


def test_local_scope_role_and_creation(client_and_repo):
    client, repo = client_and_repo
    session_fixture(client, repo)
    local = Local(id=7, nombre="Bar", tipo="establecimiento")
    repo.memberships.side_effect = lambda user, local_id=None: [(local, "encargado")] if local_id in (None, 7) else []

    assert client.get("/api/locals").json == {"locals": [
        {"id": "7", "nombre": "Bar", "tipo": "establecimiento", "rol": "encargado"}
    ]}
    repo.memberships.assert_called_with(4)
    assert client.get("/api/locals/7").status_code == 200
    repo.memberships.assert_called_with(4, 7)
    assert client.get("/api/locals/8").status_code == 404
    repo.memberships.assert_called_with(4, 8)

    def assign_id(local, *_):
        local.id = 9

    repo.add_local_with_owner.side_effect = assign_id
    created = client.post("/api/locals", headers=csrf_headers(client), json={"nombre": " Patio ", "tipo": "privado"})
    assert created.status_code == 201
    assert created.json["local"] == {"id": "9", "nombre": "Patio", "tipo": "privado", "rol": "dueno"}
    assert repo.add_local_with_owner.call_args.args[1:] == (4, NOW)


def test_local_and_membership_share_one_database_transaction(client_and_repo, monkeypatch):
    client, repo = client_and_repo
    session = session_fixture(client, repo)
    database = Mock()
    attempted = []

    def add(row):
        attempted.append(row)
        if isinstance(row, Local):
            row.id = 12
        if isinstance(row, UsuarioLocal):
            raise RuntimeError("fallo de membresía simulado")

    database.add.side_effect = add
    database.scalar.return_value = session
    outcomes = []

    @contextmanager
    def begin():
        try:
            yield database
        except Exception:
            outcomes.append("rollback")
            raise
        else:
            outcomes.append("commit")

    headers = csrf_headers(client)
    client.application.extensions["auth_sessions"] = Mock(begin=begin)
    monkeypatch.setattr(controller, "AuthRepository", AuthRepository)
    result = client.post("/api/locals", headers=headers, json={"nombre": "Local", "tipo": "privado"})
    assert result.status_code == 500
    assert outcomes == ["rollback"]
    database.flush.assert_called_once_with()
    assert isinstance(attempted[0], Local)
    assert (attempted[1].usuario_id, attempted[1].local_id, attempted[1].rol) == (4, 12, "dueno")


def test_https_cookies_are_secure_and_cross_origin_posts_fail(client_and_repo):
    client, repo = client_and_repo
    https = "https://barflow.example"
    client.application.config.update(AUTH_ORIGIN=https, AUTH_CSRF_KEY="k" * 32)
    csrf = client.get("/api/csrf", base_url=https)
    cookie = csrf.headers["Set-Cookie"]
    assert cookie.startswith("__Host-barflow_csrf=")
    assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"))
    response = client.post("/api/auth/register", base_url=https, json={"email": EMAIL, "password": PASSWORD},
                           headers={"Origin": "https://example.net", "X-CSRF-Token": csrf.json["csrfToken"]})
    assert response.status_code == 403
    assert response.headers.get("Access-Control-Allow-Origin") is None
    repo.add_user.assert_not_called()

    repo.user_by_email.return_value = Usuario(id=4, email=EMAIL, password_hash=auth.PASSWORD_HASHER.hash(PASSWORD))
    login = client.post("/api/auth/login", base_url=https, json={"email": EMAIL, "password": PASSWORD},
                        headers={"Origin": https, "X-CSRF-Token": csrf.json["csrfToken"]})
    assert login.status_code == 200
    session_cookie = next(cookie for cookie in login.headers.getlist("Set-Cookie")
                          if cookie.startswith("__Host-barflow_session="))
    assert all(flag in session_cookie for flag in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"))


def test_repository_filters_membership_in_sql_and_locks_sessions():
    database = Mock()
    database.execute.return_value = []
    repository = AuthRepository(database)
    assert repository.memberships(13, 21) == []
    statement = database.execute.call_args.args[0]
    compiled = statement.compile()
    assert "usuario_local.usuario_id =" in str(compiled)
    assert "usuario_local.rol IN" in str(compiled)
    assert "local.id =" in str(compiled)
    assert 13 in compiled.params.values() and 21 in compiled.params.values()
    assert ("dueno", "encargado") in map(tuple, (v for v in compiled.params.values() if isinstance(v, list)))
    repository.session_for_update("a" * 64)
    assert str(database.scalar.call_args.args[0].compile()).endswith("FOR UPDATE")

def test_auth_sessions_enabled_only_for_allowed_databases(monkeypatch):
    from unittest.mock import Mock

    from sqlalchemy.engine import URL

    import backend.app as app_module
    from backend.app.config import Settings

    cases = (
        ("barflow_dev", True),
        ("barflow_mvp", True),
        ("barflow_test", False),
        ("otra_base", False),
    )

    for database_name, expected in cases:
        url = URL.create(
            "mysql+pymysql",
            username="usuario_ficticio",
            password="clave_ficticia",
            host="127.0.0.1",
            port=3307,
            database=database_name,
        )

        settings = Settings(
            database_url=url,
            debug=False,
            port=5000,
        )

        fake_engine = Mock()

        with monkeypatch.context() as patcher:
            patcher.setattr(
                app_module,
                "load_settings",
                lambda: settings,
            )
            patcher.setattr(
                app_module,
                "create_database_engine",
                lambda configured_url: fake_engine,
            )

            app = app_module.create_app()

        actual = "auth_sessions" in app.extensions

        assert actual is expected, (
            f"Base {database_name}: "
            f"esperado={expected}, obtenido={actual}"
        )