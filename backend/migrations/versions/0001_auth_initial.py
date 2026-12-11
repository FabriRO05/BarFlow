"""Esquema inicial de usuarios, locales, invitaciones y sesiones."""

import sqlalchemy as sa
from alembic import op
from alembic.operations import Operations
from sqlalchemy.dialects import mysql

revision = "0001_auth_initial"
down_revision = None
branch_labels = None
depends_on = None


def create_initial_schema(operations: Operations) -> None:
    operations.create_table(
        "usuario",
        sa.Column("id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("email", mysql.VARCHAR(254), nullable=False),
        sa.Column("email_normalizado", mysql.VARCHAR(254, charset="utf8mb4", collation="utf8mb4_0900_bin"), nullable=False),
        sa.Column("password_hash", mysql.VARCHAR(255), nullable=False),
        sa.Column("creado_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("actualizado_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("email_normalizado", name="uq_usuario_email_normalizado"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    operations.create_table(
        "local",
        sa.Column("id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("nombre", mysql.VARCHAR(150), nullable=False),
        sa.Column("tipo", mysql.VARCHAR(30, charset="utf8mb4", collation="utf8mb4_0900_bin"), nullable=False),
        sa.Column("creado_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("tipo IN ('establecimiento', 'privado')", name="ck_local_tipo"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    operations.create_table(
        "usuario_local",
        sa.Column("id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("usuario_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("local_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("rol", mysql.VARCHAR(20, charset="utf8mb4", collation="utf8mb4_0900_bin"), nullable=False),
        sa.Column("creado_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("usuario_id", "local_id", name="uq_usuario_local_usuario_local"),
        sa.CheckConstraint("rol IN ('dueno', 'encargado')", name="ck_usuario_local_rol"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    operations.create_table(
        "invitacion_empleado",
        sa.Column("id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("local_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("creado_por_usuario_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("token_hash", mysql.CHAR(64), nullable=False),
        sa.Column("creado_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("vence_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("usado_en", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("revocado_en", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("usado_por_usuario_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_invitacion_empleado_token_hash"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    operations.create_table(
        "sesion_usuario",
        sa.Column("id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("usuario_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("token_hash", mysql.CHAR(64), nullable=False),
        sa.Column("creado_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("ultimo_acceso_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("vence_en", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("revocado_en", mysql.DATETIME(fsp=6), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_sesion_usuario_token_hash"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )

    # Crear los índices antes de las claves foráneas evita depender de índices implícitos.
    operations.create_index("ix_usuario_local_local_id", "usuario_local", ["local_id"])
    operations.create_index("ix_invitacion_empleado_local_id", "invitacion_empleado", ["local_id"])
    operations.create_index("ix_invitacion_empleado_creado_por_usuario_id", "invitacion_empleado", ["creado_por_usuario_id"])
    operations.create_index("ix_invitacion_empleado_usado_por_usuario_id", "invitacion_empleado", ["usado_por_usuario_id"])
    operations.create_index("ix_sesion_usuario_usuario_id", "sesion_usuario", ["usuario_id"])

    operations.create_foreign_key("fk_usuario_local_usuario", "usuario_local", "usuario", ["usuario_id"], ["id"])
    operations.create_foreign_key("fk_usuario_local_local", "usuario_local", "local", ["local_id"], ["id"])
    operations.create_foreign_key("fk_invitacion_empleado_local", "invitacion_empleado", "local", ["local_id"], ["id"])
    operations.create_foreign_key("fk_invitacion_empleado_creador", "invitacion_empleado", "usuario", ["creado_por_usuario_id"], ["id"])
    operations.create_foreign_key("fk_invitacion_empleado_receptor", "invitacion_empleado", "usuario", ["usado_por_usuario_id"], ["id"])
    operations.create_foreign_key("fk_sesion_usuario_usuario", "sesion_usuario", "usuario", ["usuario_id"], ["id"])


def upgrade() -> None:
    create_initial_schema(Operations(op.get_context()))


def downgrade() -> None:
    raise NotImplementedError("Revertir el esquema inicial requiere una revisión destructiva autorizada.")
