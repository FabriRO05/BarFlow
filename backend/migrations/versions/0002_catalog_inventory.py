"""Esquema aditivo de BarFlow."""

import sqlalchemy as sa
from alembic import op
from alembic.operations import Operations
from sqlalchemy.dialects import mysql

revision = "0002_catalog_inventory"
down_revision = "0001_auth_initial"
branch_labels = None
depends_on = None


def create_schema(operations: Operations) -> None:
    operations.create_table(
        'bebida_base',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('nombre', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('marca', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('categoria', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('grado_alcoholico', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('servicio_ml', mysql.INTEGER(unsigned=True), nullable=True),
        sa.CheckConstraint('grado_alcoholico BETWEEN 0 AND 100', name='ck_bebida_base_grado'),
        sa.CheckConstraint('servicio_ml > 0', name='ck_bebida_base_servicio'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('nombre', 'marca', 'categoria', name='uq_bebida_base_identidad'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_table(
        'presentacion_base',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('bebida_base_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('envase', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('volumen_ml', mysql.INTEGER(unsigned=True), nullable=False),
        sa.CheckConstraint('volumen_ml > 0', name='ck_presentacion_base_volumen'),
        sa.ForeignKeyConstraint(['bebida_base_id'], ['bebida_base.id'], name='fk_presentacion_base_bebida'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('bebida_base_id', 'envase', 'volumen_ml', name='uq_presentacion_base_formato'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_table(
        'bebida',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('bebida_base_id', mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column('nombre', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('marca', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('categoria', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('grado_alcoholico', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('servicio_ml', mysql.INTEGER(unsigned=True), nullable=True),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint('grado_alcoholico BETWEEN 0 AND 100', name='ck_bebida_grado'),
        sa.CheckConstraint('servicio_ml > 0', name='ck_bebida_servicio'),
        sa.ForeignKeyConstraint(['bebida_base_id'], ['bebida_base.id'], name='fk_bebida_origen'),
        sa.ForeignKeyConstraint(['local_id'], ['local.id'], name='fk_bebida_local'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'bebida_base_id', name='uq_bebida_local_origen'),
        sa.UniqueConstraint('local_id', 'id', name='uq_bebida_local_id'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_table(
        'presentacion',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('bebida_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('presentacion_base_id', mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column('envase', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('volumen_ml', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('costo', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint('costo >= 0', name='ck_presentacion_costo'),
        sa.CheckConstraint('volumen_ml > 0', name='ck_presentacion_volumen'),
        sa.ForeignKeyConstraint(['local_id', 'bebida_id'], ['bebida.local_id', 'bebida.id'], name='fk_presentacion_bebida'),
        sa.ForeignKeyConstraint(['presentacion_base_id'], ['presentacion_base.id'], name='fk_presentacion_origen'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'bebida_id', 'envase', 'volumen_ml', name='uq_presentacion_formato'),
        sa.UniqueConstraint('local_id', 'bebida_id', 'id', name='uq_presentacion_local_bebida_id'),
        sa.UniqueConstraint('local_id', 'id', name='uq_presentacion_local_id'),
        sa.UniqueConstraint('local_id', 'presentacion_base_id', name='uq_presentacion_local_origen'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_table(
        'ubicacion',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('nombre', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(['local_id'], ['local.id'], name='fk_ubicacion_local'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'id', name='uq_ubicacion_local_id'),
        sa.UniqueConstraint('local_id', 'nombre', name='uq_ubicacion_nombre'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_table(
        'item_stock',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('presentacion_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('ubicacion_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('cantidad', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('minimo', mysql.INTEGER(unsigned=True), nullable=False),
        sa.ForeignKeyConstraint(['local_id', 'presentacion_id'], ['presentacion.local_id', 'presentacion.id'], name='fk_item_stock_presentacion'),
        sa.ForeignKeyConstraint(['local_id', 'ubicacion_id'], ['ubicacion.local_id', 'ubicacion.id'], name='fk_item_stock_ubicacion'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'id', name='uq_item_stock_local_id'),
        sa.UniqueConstraint('local_id', 'presentacion_id', 'ubicacion_id', name='uq_item_stock_dimensiones'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_index('ix_item_stock_local_ubicacion', 'item_stock', ['local_id', 'ubicacion_id'], unique=False)
    operations.create_table(
        'movimiento_stock',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('item_stock_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('usuario_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('tipo', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('delta', mysql.BIGINT(), nullable=False),
        sa.Column('cantidad_anterior', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('cantidad_resultante', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('motivo', mysql.VARCHAR(length=255), nullable=False),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("(tipo = 'entrada' AND delta > 0) OR (tipo = 'salida' AND delta < 0) OR (tipo = 'ajuste' AND delta <> 0)", name='ck_movimiento_stock_tipo_delta'),
        sa.CheckConstraint('cantidad_anterior + delta = cantidad_resultante', name='ck_movimiento_stock_balance'),
        sa.ForeignKeyConstraint(['local_id', 'item_stock_id'], ['item_stock.local_id', 'item_stock.id'], name='fk_movimiento_stock_item'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name='fk_movimiento_stock_usuario'),
        sa.PrimaryKeyConstraint('id'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB',
    )
    operations.create_index('ix_movimiento_stock_local_fecha', 'movimiento_stock', ['local_id', 'creado_en', 'id'], unique=False)


def upgrade() -> None:
    create_schema(Operations(op.get_context()))


def downgrade() -> None:
    raise NotImplementedError("Revertir este esquema requiere una revisión destructiva autorizada.")
