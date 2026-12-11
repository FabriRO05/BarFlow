from alembic import context

from backend.app.config import load_settings
from backend.app.database import create_database_engine
from backend.app.models import Base


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(dialect_name="mysql", target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_database_engine(load_settings().database_url)
    if engine is None:
        raise RuntimeError("Alembic requiere una configuración MySQL válida de BarFlow.")

    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
