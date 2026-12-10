from sqlalchemy.exc import DisconnectionError, InterfaceError, OperationalError, TimeoutError

from ..repositories.health import HealthRepository


def database_available(repository: HealthRepository) -> bool:
    try:
        return repository.ping()
    except (OperationalError, InterfaceError, DisconnectionError, TimeoutError):
        return False
