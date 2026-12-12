import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from ipaddress import ip_address
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import URL

_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
_MYSQL_PORT = 3307
_FLASK_PORT = 5000
_DNS_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    database_url: URL | None = field(repr=False)
    debug: bool
    port: int
    auth_origin: str = "http://127.0.0.1:5173"
    auth_csrf_key: str | None = field(default=None, repr=False)
    gemini_api_key: str | None = field(default=None, repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"


def load_settings() -> Settings:
    try:
        file_values = dotenv_values(_ENV_FILE, interpolate=False)
    except (OSError, UnicodeError) as error:
        _logger.warning("No se pudo leer backend/.env (%s).", type(error).__name__)
        return Settings(database_url=None, debug=False, port=_FLASK_PORT)

    env = {**file_values, **os.environ}

    debug_value = (env.get("FLASK_DEBUG") or "").strip().casefold()
    debug = debug_value in {"1", "true", "yes", "on"}
    if not debug and debug_value not in {"", "0", "false", "no", "off"}:
        _logger.warning("FLASK_DEBUG inválido. Se usará el modo de depuración desactivado.")

    port_value = env.get("FLASK_PORT")
    port = _parse_port(port_value)
    if port is None and port_value:
        _logger.warning("FLASK_PORT inválido. Se usará el puerto %s.", _FLASK_PORT)

    return Settings(
        database_url=_load_database_url(env),
        debug=debug,
        port=port or _FLASK_PORT,
        auth_origin=(env.get("AUTH_ORIGIN") or Settings.auth_origin).strip(),
        auth_csrf_key=env.get("AUTH_CSRF_KEY") or None,
        gemini_api_key=(os.environ.get("GEMINI_API_KEY") or "").strip() or None,
        gemini_model=(os.environ.get("GEMINI_MODEL") or Settings.gemini_model).strip(),
    )


def _load_database_url(env: Mapping[str, str | None]) -> URL | None:
    host = (env.get("DB_HOST") or "").strip()
    port = _parse_port(env.get("DB_PORT"))
    name = (env.get("DB_NAME") or "").strip()
    user = (env.get("DB_USER") or "").strip()
    password = env.get("DB_PASSWORD")

    valid_fields = {
        "DB_HOST": _valid_host(host),
        "DB_PORT": port == _MYSQL_PORT,
        "DB_NAME": bool(name) and "\0" not in name,
        "DB_USER": bool(user) and "\0" not in user and user.casefold() != "root",
        "DB_PASSWORD": bool(password),
    }
    invalid_fields = [field_name for field_name, valid in valid_fields.items() if not valid]
    if invalid_fields:
        _logger.warning("Configuración MySQL incompleta o inválida (%s).", ", ".join(invalid_fields))
        return None

    return URL.create(
        "mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=name,
    )


def _parse_port(value: str | None) -> int | None:
    digits = (value or "").strip()
    if not digits.isascii() or not digits.isdecimal() or len(digits) > 5:
        return None
    port = int(digits)
    return port if 1 <= port <= 65535 else None


def _valid_host(host: str) -> bool:
    if any(character.isspace() or not character.isprintable() for character in host):
        return False

    try:
        ip_address(host)
    except ValueError:
        hostname = host.removesuffix(".")
        return (
            len(hostname) <= 253
            and not hostname.replace(".", "").isdecimal()
            and all(_DNS_LABEL.fullmatch(label) for label in hostname.split("."))
        )
    return True
