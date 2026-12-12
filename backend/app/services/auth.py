import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from unicodedata import normalize

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from email_validator import EmailNotValidError, validate_email
from sqlalchemy.exc import IntegrityError

from ..models import Local, SesionUsuario, Usuario
from ..repositories.auth import AuthRepository

IDLE_TIMEOUT = timedelta(minutes=30)
SESSION_LIFETIME = timedelta(hours=12)
OPAQUE_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1, type=Type.ID)
DUMMY_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))


class AuthError(Exception):
    def __init__(self, status: int, message: str, *, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def normalize_email(value: object) -> tuple[str, str]:
    if not isinstance(value, str):
        raise AuthError(400, "Ingresá un correo válido.")
    email = value.strip()
    normal = normalize("NFC", email).casefold()
    if len(email) > 254 or len(normal) > 254:
        raise AuthError(400, "Ingresá un correo válido.")
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError:
        raise AuthError(400, "Ingresá un correo válido.") from None
    return email, normal


def register(repo: AuthRepository, data: dict) -> None:
    email, normal = normalize_email(data.get("email"))
    password = data.get("password")
    if not isinstance(password, str) or not 15 <= len(password) <= 128:
        raise AuthError(400, "La contraseña debe tener entre 15 y 128 caracteres.")
    try:
        password_hash = PASSWORD_HASHER.hash(password)
    except UnicodeEncodeError:
        raise AuthError(400, "Ingresá una contraseña válida.") from None
    now = utc_now()
    try:
        repo.add_user(Usuario(
            email=email, email_normalizado=normal, password_hash=password_hash,
            creado_en=now, actualizado_en=now,
        ))
    except IntegrityError as error:
        if getattr(error.orig, "args", ())[:1] == (1062,):
            return
        raise


def login(repo: AuthRepository, data: dict) -> tuple[Usuario, str]:
    invalid = AuthError(401, "Correo o contraseña incorrectos.")
    password = data.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        raise invalid
    try:
        _, email = normalize_email(data.get("email"))
    except AuthError:
        raise invalid from None
    user = repo.user_by_email(email)
    try:
        PASSWORD_HASHER.verify(user.password_hash if user is not None else DUMMY_HASH, password)
    except (VerificationError, InvalidHashError, UnicodeEncodeError):
        raise invalid from None
    if user is None:
        raise invalid

    token = secrets.token_urlsafe(32)
    now = utc_now()
    repo.add_session(SesionUsuario(
        usuario_id=user.id, token_hash=hash_token(token), creado_en=now,
        ultimo_acceso_en=now, vence_en=now + SESSION_LIFETIME,
    ))
    return user, token


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def active_session(repo: AuthRepository, token: str) -> SesionUsuario | None:
    if not OPAQUE_TOKEN.fullmatch(token):
        return None
    session = repo.session_for_update(hash_token(token))
    now = utc_now()
    if (
        session is None or session.revocado_en is not None
        or now >= session.vence_en or now >= session.ultimo_acceso_en + IDLE_TIMEOUT
    ):
        return None
    return session


def local_data(local: Local, role: str) -> dict:
    return {"id": str(local.id), "nombre": local.nombre, "tipo": local.tipo, "rol": role}


def create_local(repo: AuthRepository, user_id: int, data: dict) -> dict:
    name = data.get("nombre")
    kind = data.get("tipo")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 150 or not name.strip().isprintable():
        raise AuthError(400, "Ingresá un nombre válido de hasta 150 caracteres.")
    if kind not in ("establecimiento", "privado"):
        raise AuthError(400, "Seleccioná un tipo de local válido.")
    now = utc_now()
    local = Local(nombre=name.strip(), tipo=kind, creado_en=now)
    repo.add_local_with_owner(local, user_id, now)
    return local_data(local, "dueno")
