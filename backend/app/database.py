import logging
from traceback import extract_tb

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL
from sqlalchemy.exc import ArgumentError

_logger = logging.getLogger(__name__)


def create_database_engine(url: URL | None) -> Engine | None:
    if url is None:
        return None

    try:
        return create_engine(
            url,
            pool_pre_ping=True,
            pool_timeout=5,
            connect_args={"connect_timeout": 5, "read_timeout": 5, "write_timeout": 5},
            hide_parameters=True,
        )
    except Exception as error:
        # El mensaje original del controlador puede incluir valores de conexión.
        frame = extract_tb(error.__traceback__)[-1]
        message = (
            f"Error al crear el motor MySQL ({type(error).__name__} "
            f"en {frame.name}:{frame.lineno})."
        )
        if isinstance(error, (ArgumentError, ValueError)):
            _logger.warning("%s", message)
            return None
        raise RuntimeError(message) from None
