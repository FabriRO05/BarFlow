import hmac
import secrets
from contextlib import contextmanager
from urllib.parse import urlsplit

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy.exc import OperationalError
from werkzeug.exceptions import HTTPException

from ..repositories.auth import AuthRepository
from ..services import auth, invitations

auth_blueprint = Blueprint("auth", __name__, url_prefix="/api")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
LOCAL_CSRF_KEY = secrets.token_bytes(32)
ANONYMOUS_AGE = 30 * 60


def cookie_name(name: str) -> str:
    prefix = "__Host-" if request.is_secure else ""
    return f"{prefix}barflow_{name}"


def cookie_options() -> dict:
    return {"httponly": True, "samesite": "Lax", "secure": request.is_secure, "path": "/"}


def origin_of(value: str) -> str:
    parsed = urlsplit(value)
    return f"{parsed.scheme}://{parsed.netloc}"


@auth_blueprint.before_request
def guard_transport() -> None:
    request.max_content_length = 8 * 1024
    if request.method == "OPTIONS":
        return
    origin = current_app.config["AUTH_ORIGIN"]
    try:
        target = urlsplit(origin)
        local = (
            target.scheme == "http" and target.hostname in LOOPBACK
            and urlsplit(request.host_url).hostname in LOOPBACK
            and request.remote_addr in LOOPBACK
        )
        allowed = target.scheme == "https" and request.is_secure or local and not request.is_secure
        valid_origin = (
            origin == origin_of(origin) and bool(target.hostname) and not target.username and not target.password
            and (target.port is None or 1 <= target.port <= 65535)
        )
    except ValueError:
        allowed = valid_origin = False
    if not allowed or not valid_origin:
        raise auth.AuthError(403, "El origen o el transporte de la solicitud no está permitido.")

    supplied = request.headers.get("Origin")
    if request.method not in {"GET", "HEAD"} and not supplied:
        try:
            supplied = origin_of(request.referrer or "")
        except ValueError:
            supplied = ""
    if (
        supplied is not None and supplied != origin
        or request.headers.get("Sec-Fetch-Site") == "cross-site"
    ):
        raise auth.AuthError(403, "El origen de la solicitud no está permitido.")


@auth_blueprint.after_request
def disable_cache(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


@auth_blueprint.errorhandler(auth.AuthError)
def auth_error(error: auth.AuthError):
    response = jsonify(error=str(error))
    response.status_code = error.status
    if error.retry_after is not None:
        response.headers["Retry-After"] = str(error.retry_after)
    return response


@auth_blueprint.errorhandler(OperationalError)
def database_error(error: OperationalError):
    current_app.logger.warning("Base no disponible para la API (%s).", type(error).__name__)
    return {"error": "El servicio no está disponible en este momento."}, 503


@auth_blueprint.errorhandler(Exception)
def unexpected_error(error: Exception):
    if isinstance(error, HTTPException):
        return {"error": "La solicitud no se pudo procesar."}, error.code
    current_app.logger.error("Error inesperado en la API (%s).", type(error).__name__)
    return {"error": "La solicitud no se pudo procesar."}, 500


@contextmanager
def transaction():
    sessions = current_app.extensions.get("auth_sessions")
    if sessions is None:
        raise auth.AuthError(503, "El servicio no está disponible en este momento.")
    with sessions.begin() as db:
        yield AuthRepository(db)


def json_data() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise auth.AuthError(400, "Enviá los datos en formato JSON.")
    return data


def current_session(repo: AuthRepository):
    return auth.active_session(repo, request.cookies.get(cookie_name("session"), ""))


def csrf_value(context: str | None, authenticated: bool) -> str:
    configured = current_app.config["AUTH_CSRF_KEY"]
    key = configured.encode("utf-8") if configured else b""
    if len(key) < 32:
        if request.is_secure or configured:
            raise auth.AuthError(503, "La protección de solicitudes no está disponible.")
        key = LOCAL_CSRF_KEY
    scope = "session" if authenticated else "anonymous"
    return hmac.digest(key, f"barflow-csrf:{scope}:{context}".encode(), "sha256").hex()


def verify_csrf(session) -> None:
    context = session.token_hash if session else request.cookies.get(cookie_name("csrf"), "")
    token = request.headers.get("X-CSRF-Token", "")
    if (
        (session is None and not auth.OPAQUE_TOKEN.fullmatch(context))
        or len(token) != 64 or not token.isascii()
        or not hmac.compare_digest(token, csrf_value(context, session is not None))
    ):
        raise auth.AuthError(403, "La verificación de seguridad falló. Volvé a intentar.")


def limit_attempt(action: str) -> None:
    limiter = current_app.extensions["auth_limiter"]
    delay = limiter.retry_after(action, request.remote_addr)
    if delay is not None:
        raise auth.AuthError(429, "Demasiadas solicitudes. Volvé a intentar más tarde.", retry_after=delay)


def require_session(repo: AuthRepository):
    session = current_session(repo)
    if session is None:
        raise auth.AuthError(401, "Iniciá sesión para continuar.")
    return session


@contextmanager
def authenticated_request(*, write: bool = False):
    with transaction() as repo:
        session = require_session(repo)
        if write:
            verify_csrf(session)
        yield repo, session
        session.ultimo_acceso_en = max(session.ultimo_acceso_en, auth.utc_now())


@auth_blueprint.get("/csrf")
def csrf():
    session_cookie = request.cookies.get(cookie_name("session"), "")
    if auth.OPAQUE_TOKEN.fullmatch(session_cookie):
        with transaction() as repo:
            session = current_session(repo)
            if session is not None:
                response = jsonify(csrfToken=csrf_value(session.token_hash, True))
                session.ultimo_acceso_en = max(session.ultimo_acceso_en, auth.utc_now())
                return response

    context = request.cookies.get(cookie_name("csrf"), "")
    if not auth.OPAQUE_TOKEN.fullmatch(context):
        context = secrets.token_urlsafe(32)
    response = jsonify(csrfToken=csrf_value(context, False))
    response.set_cookie(cookie_name("csrf"), context, max_age=ANONYMOUS_AGE, **cookie_options())
    if session_cookie:
        response.delete_cookie(cookie_name("session"), **cookie_options())
    return response


@auth_blueprint.post("/auth/register")
def register():
    with transaction() as repo:
        active = current_session(repo)
        verify_csrf(active)
        limit_attempt("register")
        auth.register(repo, json_data())
        if active is not None:
            active.ultimo_acceso_en = max(active.ultimo_acceso_en, auth.utc_now())
    return {"message": "Solicitud recibida. Podés intentar iniciar sesión."}, 202


@auth_blueprint.post("/auth/login")
def login():
    with transaction() as repo:
        previous = current_session(repo)
        verify_csrf(previous)
        limit_attempt("login")
        user, token = auth.login(repo, json_data())
        if previous is not None:
            previous.revocado_en = auth.utc_now()
        data = {"id": str(user.id), "email": user.email}
    response = jsonify(user=data)
    response.set_cookie(
        cookie_name("session"), token, max_age=int(auth.SESSION_LIFETIME.total_seconds()), **cookie_options()
    )
    response.delete_cookie(cookie_name("csrf"), **cookie_options())
    return response


@auth_blueprint.post("/auth/logout")
def logout():
    with authenticated_request(write=True) as (_, session):
        session.revocado_en = auth.utc_now()
    response = Response(status=204)
    response.delete_cookie(cookie_name("session"), **cookie_options())
    response.delete_cookie(cookie_name("csrf"), **cookie_options())
    return response


@auth_blueprint.get("/auth/session")
def session():
    with authenticated_request() as (repo, active):
        user = repo.user_by_id(active.usuario_id)
        return {"user": {"id": str(user.id), "email": user.email}}


@auth_blueprint.post("/locals")
def create_local():
    with authenticated_request(write=True) as (repo, active):
        return {"local": auth.create_local(repo, active.usuario_id, json_data())}, 201


@auth_blueprint.get("/locals")
def list_locals():
    with authenticated_request() as (repo, active):
        return {"locals": [auth.local_data(local, role) for local, role in repo.memberships(active.usuario_id)]}


@auth_blueprint.get("/locals/<int:local_id>")
def get_local(local_id: int):
    with authenticated_request() as (repo, active):
        matches = repo.memberships(active.usuario_id, local_id) if 0 < local_id < 2**64 else []
        if not matches:
            raise auth.AuthError(404, "Local no disponible.")
        return {"local": auth.local_data(*matches[0])}


@auth_blueprint.post("/locals/<int:local_id>/invitations")
def issue_invitation(local_id: int):
    with authenticated_request(write=True) as (repo, active):
        invitation, token = invitations.issue(
            repo, active.usuario_id, local_id, lambda: limit_attempt("issue_invitation")
        )
    origin = current_app.config["AUTH_ORIGIN"]
    return {"invitation": invitation, "enlace": f"{origin}/#invitacion={token}"}, 201


@auth_blueprint.get("/locals/<int:local_id>/invitations")
def list_invitations(local_id: int):
    with authenticated_request() as (repo, active):
        return {"invitations": invitations.list_for_owner(repo, active.usuario_id, local_id)}


@auth_blueprint.post("/locals/<int:local_id>/invitations/<int:invitation_id>/revoke")
def revoke_invitation(local_id: int, invitation_id: int):
    with authenticated_request(write=True) as (repo, active):
        return {"invitation": invitations.revoke(repo, active.usuario_id, local_id, invitation_id)}


@auth_blueprint.post("/invitations/preview")
def preview_invitation():
    with transaction() as repo:
        active = current_session(repo)
        verify_csrf(active)
        limit_attempt("preview_invitation")
        result = invitations.preview(repo, json_data().get("token"))
        if active is not None:
            active.ultimo_acceso_en = max(active.ultimo_acceso_en, auth.utc_now())
        return {"invitation": result}


@auth_blueprint.post("/invitations/accept")
def accept_invitation():
    with authenticated_request(write=True) as (repo, active):
        limit_attempt("accept_invitation")
        return {"local": invitations.accept(repo, active.usuario_id, json_data().get("token"))}, 201
