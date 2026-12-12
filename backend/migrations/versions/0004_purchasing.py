"""Esquema aditivo de compras y recepciones."""

import sqlalchemy as sa
from alembic import op
from alembic.operations import Operations
from sqlalchemy.dialects import mysql

revision = "0004_purchasing"
down_revision = "0003_events_calculation"
branch_labels = None
depends_on = None


def create_schema(operations: Operations) -> None:
    operations.create_unique_constraint('uq_movimiento_stock_local_id', 'movimiento_stock', ['local_id', 'id'])
    operations.create_table(
        'lista_compra',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('calculo_id', mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column('tipo', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('titulo', mysql.VARCHAR(length=150), nullable=False),
        sa.Column('estado', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('moneda', mysql.CHAR(length=3), nullable=False),
        sa.Column('creado_por', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('creado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.Column('activado_en', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('cancelado_en', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('revision', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('clave_idempotencia', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('huella_solicitud', mysql.CHAR(length=64), nullable=False),
        sa.CheckConstraint("(tipo = 'evento' AND calculo_id IS NOT NULL) OR (tipo = 'reposicion' AND calculo_id IS NULL)", name='ck_lista_compra_tipo'),
        sa.CheckConstraint("estado IN ('borrador', 'activa', 'cerrada', 'cancelada')", name='ck_lista_compra_estado'),
        sa.CheckConstraint("moneda = 'ARS' AND revision > 0", name='ck_lista_compra_moneda_revision'),
        sa.ForeignKeyConstraint(
            ['creado_por'],
            ['usuario.id'],
            name='fk_lista_compra_usuario',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'calculo_id'],
            ['calculo_evento.local_id', 'calculo_evento.id'],
            name='fk_lista_compra_calculo',
        ),
        sa.ForeignKeyConstraint(
            ['local_id'],
            ['local.id'],
            name='fk_lista_compra_local',
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'clave_idempotencia', name='uq_lista_compra_clave'),
        sa.UniqueConstraint('local_id', 'id', name='uq_lista_compra_local_id'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB'
    )
    operations.create_index('ix_lista_compra_local_calculo', 'lista_compra', ['local_id', 'calculo_id', 'id'], unique=False)
    operations.create_index('ix_lista_compra_local_estado_fecha', 'lista_compra', ['local_id', 'estado', 'creado_en', 'id'], unique=False)
    operations.create_index('ix_lista_compra_local_fecha', 'lista_compra', ['local_id', 'creado_en', 'id'], unique=False)
    operations.create_table(
        'item_lista_compra',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('lista_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('presentacion_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('bebida_nombre', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('bebida_marca', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('envase', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('volumen_envase_ml', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('origen', mysql.VARCHAR(length=16), nullable=False),
        sa.Column('cantidad_objetivo', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('stock_observado', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('cantidad_sugerida', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('cantidad_planificada', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('detalle_origen', sa.JSON(), nullable=False),
        sa.Column('costo_unitario_estimado', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('costo_unitario_compra', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('comprado_en', mysql.DATETIME(fsp=6), nullable=True),
        sa.Column('comprado_por', mysql.BIGINT(unsigned=True), nullable=True),
        sa.CheckConstraint("origen IN ('evento', 'minimo', 'manual')", name='ck_item_compra_origen'),
        sa.CheckConstraint('(comprado_en IS NULL AND comprado_por IS NULL AND costo_unitario_compra IS NULL) OR (comprado_en IS NOT NULL AND comprado_por IS NOT NULL AND cantidad_planificada > 0)', name='ck_item_compra_marca'),
        sa.CheckConstraint('volumen_envase_ml > 0 AND (costo_unitario_estimado IS NULL OR costo_unitario_estimado >= 0) AND (costo_unitario_compra IS NULL OR costo_unitario_compra >= 0)', name='ck_item_compra_volumen_costos'),
        sa.ForeignKeyConstraint(
            ['comprado_por'],
            ['usuario.id'],
            name='fk_item_compra_usuario',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'lista_id'],
            ['lista_compra.local_id', 'lista_compra.id'],
            name='fk_item_compra_lista',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'presentacion_id'],
            ['presentacion.local_id', 'presentacion.id'],
            name='fk_item_compra_presentacion',
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'lista_id', 'id', name='uq_item_compra_lista_id'),
        sa.UniqueConstraint('local_id', 'lista_id', 'presentacion_id', name='uq_item_compra_presentacion'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB'
    )
    operations.create_index('ix_item_compra_local_presentacion', 'item_lista_compra', ['local_id', 'presentacion_id'], unique=False)
    operations.create_table(
        'recepcion_compra',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('lista_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('confirmado_por', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('confirmado_en', mysql.DATETIME(fsp=6), nullable=False),
        sa.Column('clave_idempotencia', mysql.VARCHAR(length=80), nullable=False),
        sa.Column('huella_solicitud', mysql.CHAR(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ['confirmado_por'],
            ['usuario.id'],
            name='fk_recepcion_compra_usuario',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'lista_id'],
            ['lista_compra.local_id', 'lista_compra.id'],
            name='fk_recepcion_compra_lista',
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'lista_id', 'clave_idempotencia', name='uq_recepcion_compra_clave'),
        sa.UniqueConstraint('local_id', 'lista_id', 'id', name='uq_recepcion_compra_lista_id'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB'
    )
    operations.create_index('ix_recepcion_compra_lista_fecha', 'recepcion_compra', ['local_id', 'lista_id', 'confirmado_en', 'id'], unique=False)
    operations.create_table(
        'item_recepcion',
        sa.Column('id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('local_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('lista_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('recepcion_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('item_lista_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('ubicacion_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('ubicacion_nombre', mysql.VARCHAR(length=100), nullable=False),
        sa.Column('cantidad', mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column('movimiento_stock_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.CheckConstraint('cantidad > 0', name='ck_item_recepcion_cantidad'),
        sa.ForeignKeyConstraint(
            ['local_id', 'lista_id', 'item_lista_id'],
            ['item_lista_compra.local_id', 'item_lista_compra.lista_id', 'item_lista_compra.id'],
            name='fk_item_recepcion_compra',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'lista_id', 'recepcion_id'],
            ['recepcion_compra.local_id', 'recepcion_compra.lista_id', 'recepcion_compra.id'],
            name='fk_item_recepcion_recepcion',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'movimiento_stock_id'],
            ['movimiento_stock.local_id', 'movimiento_stock.id'],
            name='fk_item_recepcion_movimiento',
        ),
        sa.ForeignKeyConstraint(
            ['local_id', 'ubicacion_id'],
            ['ubicacion.local_id', 'ubicacion.id'],
            name='fk_item_recepcion_ubicacion',
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('local_id', 'lista_id', 'recepcion_id', 'item_lista_id', 'ubicacion_id', name='uq_item_recepcion_destino'),
        sa.UniqueConstraint('movimiento_stock_id', name='uq_item_recepcion_movimiento'),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_0900_bin',
        mysql_engine='InnoDB'
    )
    operations.create_index('ix_item_recepcion_lista_item', 'item_recepcion', ['local_id', 'lista_id', 'item_lista_id'], unique=False)


def upgrade() -> None:
    create_schema(Operations(op.get_context()))


def downgrade() -> None:
    raise NotImplementedError("Revertir este esquema requiere una revisión destructiva autorizada.")
