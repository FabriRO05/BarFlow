"""Esquema aditivo de recomendaciones y feedback."""

import sqlalchemy as sa
from alembic import op
from alembic.operations import Operations
from sqlalchemy.dialects import mysql

revision = "0005_ai_recommendations"
down_revision = "0004_purchasing"
branch_labels = None
depends_on = None

INNODB = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def identifier(name):
    return sa.Column(name, mysql.BIGINT(unsigned=True), nullable=False)


def timestamp(name, *, nullable=False):
    return sa.Column(name, mysql.DATETIME(fsp=6), nullable=nullable)


def create_schema(operations: Operations) -> None:
    operations.create_table(
        "sugerencia_ia",
        identifier("id"),
        identifier("local_id"),
        identifier("calculo_id"),
        identifier("solicitante_id"),
        sa.Column("version", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("contrato_version", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("modelo", mysql.VARCHAR(80), nullable=False),
        sa.Column("estado", mysql.VARCHAR(16), nullable=False),
        sa.Column("clave_idempotencia", mysql.VARCHAR(80), nullable=False),
        sa.Column("huella_solicitud", mysql.CHAR(64), nullable=False),
        timestamp("creado_en"),
        timestamp("vence_en"),
        timestamp("finalizado_en", nullable=True),
        sa.Column("motivo_fallback", mysql.VARCHAR(40), nullable=True),
        sa.Column("advertencias", sa.JSON(none_as_null=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("local_id", "id", name="uq_sugerencia_ia_local_id"),
        sa.UniqueConstraint("local_id", "calculo_id", "id", name="uq_sugerencia_ia_calculo_id"),
        sa.UniqueConstraint("local_id", "calculo_id", "version", name="uq_sugerencia_ia_version"),
        sa.UniqueConstraint("local_id", "solicitante_id", "clave_idempotencia", name="uq_sugerencia_ia_clave"),
        sa.ForeignKeyConstraint(["local_id", "calculo_id"], ["calculo_evento.local_id", "calculo_evento.id"],
                                name="fk_sugerencia_ia_calculo"),
        sa.ForeignKeyConstraint(["solicitante_id"], ["usuario.id"], name="fk_sugerencia_ia_usuario"),
        sa.CheckConstraint("version > 0 AND contrato_version > 0", name="ck_sugerencia_ia_version"),
        sa.CheckConstraint(
            "(estado = 'pendiente' AND finalizado_en IS NULL AND motivo_fallback IS NULL AND advertencias IS NULL)"
            " OR (estado = 'lista' AND finalizado_en IS NOT NULL AND motivo_fallback IS NULL AND advertencias IS NOT NULL)"
            " OR (estado = 'fallback' AND finalizado_en IS NOT NULL AND motivo_fallback IS NOT NULL AND advertencias IS NULL)",
            name="ck_sugerencia_ia_estado",
        ),
        **INNODB,
    )
    operations.create_index("ix_sugerencia_ia_pendiente", "sugerencia_ia", ["local_id", "estado", "vence_en", "id"])
    operations.create_index("ix_sugerencia_ia_cuota", "sugerencia_ia", ["local_id", "solicitante_id", "creado_en", "id"])
    operations.create_index("ix_sugerencia_ia_historial", "sugerencia_ia", ["local_id", "calculo_id", "id"])
    operations.create_table(
        "item_sugerencia_ia",
        identifier("id"),
        identifier("local_id"),
        identifier("calculo_id"),
        identifier("sugerencia_id"),
        identifier("bebida_id"),
        sa.Column("cantidad_envases", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("justificacion", mysql.VARCHAR(240), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("local_id", "sugerencia_id", "bebida_id", name="uq_item_sugerencia_ia_bebida"),
        sa.ForeignKeyConstraint(["local_id", "calculo_id", "sugerencia_id"],
                                ["sugerencia_ia.local_id", "sugerencia_ia.calculo_id", "sugerencia_ia.id"],
                                name="fk_item_sugerencia_ia_sugerencia"),
        sa.ForeignKeyConstraint(
            ["local_id", "calculo_id", "bebida_id"],
            ["necesidad_bebida.local_id", "necesidad_bebida.calculo_id", "necesidad_bebida.bebida_id"],
            name="fk_item_sugerencia_ia_necesidad",
        ),
        **INNODB,
    )
    operations.create_table(
        "feedback_ia",
        identifier("id"),
        identifier("local_id"),
        identifier("sugerencia_id"),
        identifier("usuario_id"),
        sa.Column("accion", mysql.VARCHAR(16), nullable=False),
        sa.Column("ajustes", sa.JSON(none_as_null=True), nullable=True),
        timestamp("creado_en"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["local_id", "sugerencia_id"], ["sugerencia_ia.local_id", "sugerencia_ia.id"],
                                name="fk_feedback_ia_sugerencia"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"], name="fk_feedback_ia_usuario"),
        sa.CheckConstraint(
            "(accion = 'ajustar' AND ajustes IS NOT NULL)"
            " OR (accion IN ('aceptar', 'rechazar') AND ajustes IS NULL)",
            name="ck_feedback_ia_accion",
        ),
        **INNODB,
    )
    operations.create_index("ix_feedback_ia_historial", "feedback_ia", ["local_id", "sugerencia_id", "id"])


def upgrade() -> None:
    create_schema(Operations(op.get_context()))


def downgrade() -> None:
    raise NotImplementedError("Revertir este esquema requiere una revisión destructiva autorizada.")
