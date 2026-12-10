from sqlalchemy import text
from sqlalchemy.engine import Engine


class HealthRepository:
    def __init__(self, engine: Engine | None) -> None:
        self._engine = engine

    def ping(self) -> bool:
        if self._engine is None:
            return False

        with self._engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
