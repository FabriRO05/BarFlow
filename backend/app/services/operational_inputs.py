import re
from datetime import UTC, datetime
from decimal import Decimal

from .auth import AuthError

MAX_STOCK = 2**32 - 1
ID_LIMIT = 2**64 - 1
DECIMAL = re.compile(r"[0-9]{1,14}(?:\.[0-9]{1,2})?")


def words(value, field, limit, *, optional=False):
    if isinstance(value, str):
        value = value.strip()
        if (optional and value == "") or (0 < len(value) <= limit and value.isprintable()):
            return value
    raise AuthError(400, f"Ingresá un valor válido para {field}.")


def integer(value, field, minimum, maximum=MAX_STOCK):
    if type(value) is not int or not minimum <= value <= maximum:
        raise AuthError(400, f"Ingresá un entero válido para {field}.")
    return value


def ident(value, field):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        value = int(value)
    return integer(value, field, 1, ID_LIMIT)


def decimal(value, field, maximum, *, optional=False):
    if optional and value in (None, ""):
        return None
    if type(value) in (int, float):
        value = str(value)
    if not isinstance(value, str) or not DECIMAL.fullmatch(value):
        raise AuthError(400, f"Ingresá {field} con hasta dos decimales.")
    number = Decimal(value)
    if number > maximum:
        raise AuthError(400, f"El valor de {field} es demasiado alto.")
    return number


def utc_date(value):
    if isinstance(value, str) and len(value) <= 40:
        try:
            date = datetime.fromisoformat(value)
            if date.utcoffset() is not None:
                utc = date.astimezone(UTC).replace(tzinfo=None)
                if utc.year >= 1000:
                    return utc
        except (ValueError, OverflowError):
            pass
    raise AuthError(400, "Ingresá la fecha y hora con zona horaria.")


def iso(value):
    return value.replace(tzinfo=UTC).isoformat(timespec="milliseconds")


def require(repo, model, row_id, *, lock=False):
    row = repo.find(model, row_id, lock=lock)
    if row is None:
        raise AuthError(404, "El recurso no está disponible en este local.")
    return row
