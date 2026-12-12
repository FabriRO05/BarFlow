"""Esquema aditivo de BarFlow."""

import sqlalchemy as sa
from alembic import op
from alembic.operations import Operations
from sqlalchemy.dialects import mysql

revision = "0003_events_calculation"
down_revision = "0002_catalog_inventory"
branch_labels = None
depends_on = None


def create_schema(operations: Operations) -> None:
    operations.create_table(
        'evento',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('nombre', mysql.VARCHAR(length=150), nullable=False),
        sa.Column('fecha', mysql.DATETIME(fsp=6), nullable=False),
        sa.Column('tipo', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('adultos', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('duracion_minutos', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('consumo', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('estado', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('ultima_version', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("consumo IN ('conservador', 'normal', 'generoso')", name='ck_evento_consumo'),
        sa.CheckConstraint("estado IN ('borrador', 'calculado')", name='ck_evento_estado'),
        sa.CheckConstraint('adultos > 0 AND duracion_minutos > 0', name='ck_evento_parametros'),
        sa.ForeignKeyConstraint(['local_id'], ['local.id'], name='fk_evento_local'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'id', name='uq_evento_local_id'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_index('ix_evento_local_fecha', 'evento', ['local_id', 'fecha', 'id'], unique=False)
    operations.create_table(
        'calculo_evento',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('evento_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('version', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('tipo', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('parametros', sa.JSON(), nullable=False),
        sa.Column('unidades_totales', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("tipo IN ('clasico', 'ajuste')", name='ck_calculo_tipo'),
        sa.CheckConstraint('version > 0 AND unidades_totales > 0', name='ck_calculo_version_unidades'),
        sa.ForeignKeyConstraint(['local_id', 'evento_id'], ['evento.local_id', 'evento.id'], name='fk_calculo_evento'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'evento_id', 'version', name='uq_calculo_evento_version'),
        sa.UniqueConstraint('local_id', 'id', name='uq_calculo_local_id'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_table(
        'necesidad_bebida',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('calculo_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('bebida_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('presentacion_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('porcentaje', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('unidades', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('servicio_ml', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('volumen_total_ml', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('volumen_envase_ml', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('estimada', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('ajustada', mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column('bebida_nombre', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('bebida_marca', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('envase', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('modo_servicio', mysql.VARCHAR(length=16), nullable=False),
        sa.CheckConstraint('porcentaje BETWEEN 0 AND 100', name='ck_necesidad_porcentaje'),
        sa.CheckConstraint('volumen_envase_ml > 0 AND servicio_ml > 0', name='ck_necesidad_volumenes'),
        sa.ForeignKeyConstraint(['local_id', 'bebida_id', 'presentacion_id'], ['presentacion.local_id', 'presentacion.bebida_id', 'presentacion.id'], name='fk_necesidad_presentacion'),
        sa.ForeignKeyConstraint(['local_id', 'calculo_id'], ['calculo_evento.local_id', 'calculo_evento.id'], name='fk_necesidad_calculo'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'calculo_id', 'bebida_id', name='uq_necesidad_calculo_bebida'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )


def upgrade() -> None:
    create_schema(Operations(op.get_context()))


def downgrade() -> None:
    raise NotImplementedError("Revertir este esquema requiere una revisión destructiva autorizada.")
