from pathlib import Path
from runpy import run_path
from unittest.mock import MagicMock, Mock

import pymysql
import pytest
from alembic import context as alembic_context
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Engine, URL
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable

from backend.app import config, database
from backend.app.models import Base


MYSQL = mysql.dialect()
BACKEND = Path(__file__).resolve().parents[1]
BIGINT = "BIGINT UNSIGNED"
DATETIME = "DATETIME(6)"
UTF8MB4_BIN = "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin"
EXPECTED_COLUMNS = {
    "usuario": {
        "id": BIGINT,
        "email": "VARCHAR(254)",
        "email_normalizado": f"VARCHAR(254) {UTF8MB4_BIN}",
        "password_hash": "VARCHAR(255)",
        "creado_en": DATETIME,
        "actualizado_en": DATETIME,
    },
    "local": {
        "id": BIGINT,
        "nombre": "VARCHAR(150)",
        "tipo": f"VARCHAR(30) {UTF8MB4_BIN}",
        "creado_en": DATETIME,
    },
    "usuario_local": {
        "id": BIGINT,
        "usuario_id": BIGINT,
        "local_id": BIGINT,
        "rol": f"VARCHAR(20) {UTF8MB4_BIN}",
        "creado_en": DATETIME,
    },
    "invitacion_empleado": {
        "id": BIGINT,
        "local_id": BIGINT,
        "creado_por_usuario_id": BIGINT,
        "token_hash": "CHAR(64)",
        "creado_en": DATETIME,
        "vence_en": DATETIME,
        "usado_en": DATETIME,
        "revocado_en": DATETIME,
        "usado_por_usuario_id": BIGINT,
    },
    "sesion_usuario": {
        "id": BIGINT,
        "usuario_id": BIGINT,
        "token_hash": "CHAR(64)",
        "creado_en": DATETIME,
        "ultimo_acceso_en": DATETIME,
        "vence_en": DATETIME,
        "revocado_en": DATETIME,
    },
}


@pytest.fixture(autouse=True)
def forbid_database(monkeypatch):
    denied = Mock(side_effect=AssertionError("La auditoría del esquema se realiza sin conexión."))
    monkeypatch.setattr(Engine, "connect", denied)
    monkeypatch.setattr(pymysql, "connect", denied)
    yield
    denied.assert_not_called()


def test_metadata_contains_exactly_the_authorized_tables():
    assert set(Base.metadata.tables) == EXPECTED_COLUMNS.keys() | {
        "bebida_base", "presentacion_base", "bebida", "presentacion", "ubicacion", "item_stock", "movimiento_stock",
        "evento", "calculo_evento", "necesidad_bebida",
        "lista_compra", "item_lista_compra", "recepcion_compra", "item_recepcion",
        "sugerencia_ia", "item_sugerencia_ia", "feedback_ia",
    }


@pytest.mark.parametrize("name", EXPECTED_COLUMNS)
def test_table_columns(name):
    table = Base.metadata.tables[name]
    assert {column.name: column.type.compile(dialect=MYSQL) for column in table.columns} == EXPECTED_COLUMNS[name]
    assert list(table.primary_key.columns.keys()) == ["id"]
    assert "id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT" in str(CreateTable(table).compile(dialect=MYSQL))
    nullable = {
        "invitacion_empleado": {"usado_en", "revocado_en", "usado_por_usuario_id"},
        "sesion_usuario": {"revocado_en"},
    }
    assert {column.name for column in table.columns if column.nullable} == nullable.get(name, set())


def test_metadata_constraints_and_indexes():
    tables = [Base.metadata.tables[name] for name in EXPECTED_COLUMNS]
    foreign_keys = {
        (table.name, column.name): foreign_key.target_fullname
        for table in tables
        for column in table.columns
        for foreign_key in column.foreign_keys
    }
    assert foreign_keys == {
        ("usuario_local", "usuario_id"): "usuario.id",
        ("usuario_local", "local_id"): "local.id",
        ("invitacion_empleado", "local_id"): "local.id",
        ("invitacion_empleado", "creado_por_usuario_id"): "usuario.id",
        ("invitacion_empleado", "usado_por_usuario_id"): "usuario.id",
        ("sesion_usuario", "usuario_id"): "usuario.id",
    }
    assert all(fk.name and fk.ondelete is None and fk.onupdate is None for table in tables for fk in table.foreign_keys)
    assert {
        (table.name, constraint.name): tuple(constraint.columns.keys())
        for table in tables
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    } == {
        ("usuario", "uq_usuario_email_normalizado"): ("email_normalizado",),
        ("usuario_local", "uq_usuario_local_usuario_local"): ("usuario_id", "local_id"),
        ("invitacion_empleado", "uq_invitacion_empleado_token_hash"): ("token_hash",),
        ("sesion_usuario", "uq_sesion_usuario_token_hash"): ("token_hash",),
    }
    assert {
        (table.name, constraint.name): str(constraint.sqltext)
        for table in tables
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    } == {
        ("local", "ck_local_tipo"): "tipo IN ('establecimiento', 'privado')",
        ("usuario_local", "ck_usuario_local_rol"): "rol IN ('dueno', 'encargado')",
    }
    assert {
        (table.name, index.name): tuple(index.columns.keys())
        for table in tables
        for index in table.indexes
    } == {
        ("usuario_local", "ix_usuario_local_local_id"): ("local_id",),
        ("invitacion_empleado", "ix_invitacion_empleado_local_id"): ("local_id",),
        ("invitacion_empleado", "ix_invitacion_empleado_creado_por_usuario_id"): ("creado_por_usuario_id",),
        ("invitacion_empleado", "ix_invitacion_empleado_usado_por_usuario_id"): ("usado_por_usuario_id",),
        ("sesion_usuario", "ix_sesion_usuario_usuario_id"): ("usuario_id",),
    }


class RecordingOperations(Operations):
    def __init__(self, migration_context):
        super().__init__(migration_context)
        self.recorded = []

    def invoke(self, operation):
        self.recorded.append(operation)


def test_initial_revision_matches_metadata_without_executing_ddl():
    alembic_config = Config(str(BACKEND / "alembic.ini"))
    assert alembic_config.get_main_option("sqlalchemy.url") is None
    revisions = list(ScriptDirectory.from_config(alembic_config).walk_revisions())
    assert [(revision.revision, revision.down_revision) for revision in revisions] == [
        ("0005_ai_recommendations", "0004_purchasing"),
        ("0004_purchasing", "0003_events_calculation"),
        ("0003_events_calculation", "0002_catalog_inventory"),
        ("0002_catalog_inventory", "0001_auth_initial"),
        ("0001_auth_initial", None),
    ]

    context = MigrationContext.configure(dialect=MYSQL)
    recorder = RecordingOperations(context)
    revisions[-1].module.create_initial_schema(recorder)
    assert [type(operation) for operation in recorder.recorded] == (
        [ops.CreateTableOp] * 5 + [ops.CreateIndexOp] * 5 + [ops.CreateForeignKeyOp] * 6
    )
    create_tables = recorder.recorded[:5]
    create_indexes = recorder.recorded[5:10]
    create_foreign_keys = recorder.recorded[10:]

    tables = {name: Base.metadata.tables[name] for name in EXPECTED_COLUMNS}
    assert {operation.table_name for operation in create_tables} == tables.keys()
    for operation in create_tables:
        model_table = CreateTable(tables[operation.table_name], include_foreign_key_constraints=[])
        migration_table = CreateTable(operation.to_table(context))
        assert str(migration_table.compile(dialect=MYSQL)) == str(model_table.compile(dialect=MYSQL))

    assert {str(CreateIndex(operation.to_index(context)).compile(dialect=MYSQL)) for operation in create_indexes} == {
        str(CreateIndex(index).compile(dialect=MYSQL)) for table in tables.values() for index in table.indexes
    }
    assert {
        str(AddConstraint(operation.to_constraint(context)).compile(dialect=MYSQL)) for operation in create_foreign_keys
    } == {
        str(AddConstraint(fk, isolate_from_table=False).compile(dialect=MYSQL))
        for table in tables.values()
        for fk in table.foreign_key_constraints
    }


@pytest.mark.parametrize(("revision", "names"), [
    ("0002_catalog_inventory", {
        "bebida_base", "presentacion_base", "bebida", "presentacion", "ubicacion", "item_stock", "movimiento_stock",
    }),
    ("0003_events_calculation", {"evento", "calculo_evento", "necesidad_bebida"}),
    ("0004_purchasing", {"lista_compra", "item_lista_compra", "recepcion_compra", "item_recepcion"}),
    ("0005_ai_recommendations", {"sugerencia_ia", "item_sugerencia_ia", "feedback_ia"}),
])
def test_operational_revisions_match_metadata_without_executing_ddl(revision, names):
    alembic_config = Config(str(BACKEND / "alembic.ini"))
    script = ScriptDirectory.from_config(alembic_config).get_revision(revision)
    context = MigrationContext.configure(dialect=MYSQL)
    recorder = RecordingOperations(context)
    script.module.create_schema(recorder)
    assert all(isinstance(operation, (ops.CreateTableOp, ops.CreateIndexOp, ops.CreateUniqueConstraintOp))
               for operation in recorder.recorded)
    added_unique = [operation for operation in recorder.recorded if isinstance(operation, ops.CreateUniqueConstraintOp)]
    if revision == "0004_purchasing":
        constraint, = added_unique
        model_key = next(key for key in Base.metadata.tables["movimiento_stock"].constraints
                         if key.name == "uq_movimiento_stock_local_id")
        assert str(AddConstraint(constraint.to_constraint(context)).compile(dialect=MYSQL)) == str(
            AddConstraint(model_key, isolate_from_table=False).compile(dialect=MYSQL)
        )
    else:
        assert not added_unique
    created = [operation for operation in recorder.recorded if isinstance(operation, ops.CreateTableOp)]
    assert len(created) == len(names)
    assert {operation.table_name for operation in created} == names

    def ddl_parts(table):
        return {
            line.strip().rstrip(",") for line in str(CreateTable(table).compile(dialect=MYSQL)).splitlines()
            if line.strip() and not line.startswith(")")
        }

    for operation in created:
        table = Base.metadata.tables[operation.table_name]
        migrated = operation.to_table(context)
        expected = ddl_parts(table)
        if revision == "0002_catalog_inventory" and table.name == "movimiento_stock":
            expected.remove("CONSTRAINT uq_movimiento_stock_local_id UNIQUE (local_id, id)")
        assert ddl_parts(migrated) == expected
        assert dict(migrated.dialect_kwargs) == dict(table.dialect_kwargs)
        assert table.dialect_options["mysql"]["engine"] == "InnoDB"
        assert all(constraint.name and constraint.ondelete is None for constraint in table.foreign_key_constraints)
    emitted_indexes = {
        str(CreateIndex(operation.to_index(context)).compile(dialect=MYSQL))
        for operation in recorder.recorded if isinstance(operation, ops.CreateIndexOp)
    }
    assert emitted_indexes == {
        str(CreateIndex(index).compile(dialect=MYSQL)) for name in names for index in Base.metadata.tables[name].indexes
    }


@pytest.mark.parametrize("offline", [True, False])
def test_alembic_environment_uses_barflow_metadata_and_configuration(monkeypatch, offline):
    url = URL.create("mysql+pymysql", host="example.invalid", database="barflow_test")
    settings = Mock(return_value=config.Settings(database_url=url, debug=False, port=5000))
    engine = MagicMock(spec=Engine)
    create_engine = Mock(return_value=engine)
    configure = Mock()
    run_migrations = Mock()
    monkeypatch.setattr(config, "load_settings", settings)
    monkeypatch.setattr(database, "create_database_engine", create_engine)
    monkeypatch.setattr(alembic_context, "is_offline_mode", Mock(return_value=offline))
    monkeypatch.setattr(alembic_context, "configure", configure)
    monkeypatch.setattr(alembic_context, "begin_transaction", MagicMock())
    monkeypatch.setattr(alembic_context, "run_migrations", run_migrations)

    run_path(str(BACKEND / "migrations" / "env.py"))

    run_migrations.assert_called_once_with()
    if offline:
        settings.assert_not_called()
        create_engine.assert_not_called()
        configure.assert_called_once_with(dialect_name="mysql", target_metadata=Base.metadata, literal_binds=True)
    else:
        settings.assert_called_once_with()
        create_engine.assert_called_once_with(url)
        configure.assert_called_once_with(
            connection=engine.connect.return_value.__enter__.return_value, target_metadata=Base.metadata
        )
        engine.dispose.assert_called_once_with()
