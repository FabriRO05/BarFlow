from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, JSON, Numeric, UniqueConstraint
from sqlalchemy.dialects.mysql import CHAR, DATETIME, INTEGER, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base
from .inventory import INNODB, identifier, timestamp


class ListaCompra(Base):
    __tablename__ = "lista_compra"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_lista_compra_local_id"),
        UniqueConstraint("local_id", "clave_idempotencia", name="uq_lista_compra_clave"),
        ForeignKeyConstraint(["local_id", "calculo_id"], ["calculo_evento.local_id", "calculo_evento.id"],
                             name="fk_lista_compra_calculo"),
        CheckConstraint("(tipo = 'evento' AND calculo_id IS NOT NULL) OR "
                        "(tipo = 'reposicion' AND calculo_id IS NULL)", name="ck_lista_compra_tipo"),
        CheckConstraint("estado IN ('borrador', 'activa', 'cerrada', 'cancelada')", name="ck_lista_compra_estado"),
        CheckConstraint("moneda = 'ARS' AND revision > 0", name="ck_lista_compra_moneda_revision"),
        Index("ix_lista_compra_local_estado_fecha", "local_id", "estado", "creado_en", "id"),
        Index("ix_lista_compra_local_fecha", "local_id", "creado_en", "id"),
        Index("ix_lista_compra_local_calculo", "local_id", "calculo_id", "id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier(ForeignKey("local.id", name="fk_lista_compra_local"))
    calculo_id: Mapped[int | None] = identifier()
    tipo: Mapped[str] = mapped_column(VARCHAR(16))
    titulo: Mapped[str] = mapped_column(VARCHAR(150))
    estado: Mapped[str] = mapped_column(VARCHAR(16))
    moneda: Mapped[str] = mapped_column(CHAR(3))
    creado_por: Mapped[int] = identifier(ForeignKey("usuario.id", name="fk_lista_compra_usuario"))
    creado_en: Mapped[datetime] = timestamp()
    activado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6))
    cancelado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6))
    revision: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    clave_idempotencia: Mapped[str] = mapped_column(VARCHAR(80))
    huella_solicitud: Mapped[str] = mapped_column(CHAR(64))


class ItemListaCompra(Base):
    __tablename__ = "item_lista_compra"
    __table_args__ = (
        UniqueConstraint("local_id", "lista_id", "id", name="uq_item_compra_lista_id"),
        UniqueConstraint("local_id", "lista_id", "presentacion_id", name="uq_item_compra_presentacion"),
        ForeignKeyConstraint(["local_id", "lista_id"], ["lista_compra.local_id", "lista_compra.id"],
                             name="fk_item_compra_lista"),
        ForeignKeyConstraint(["local_id", "presentacion_id"], ["presentacion.local_id", "presentacion.id"],
                             name="fk_item_compra_presentacion"),
        CheckConstraint("origen IN ('evento', 'minimo', 'manual')", name="ck_item_compra_origen"),
        CheckConstraint("volumen_envase_ml > 0 AND (costo_unitario_estimado IS NULL OR costo_unitario_estimado >= 0) "
                        "AND (costo_unitario_compra IS NULL OR costo_unitario_compra >= 0)",
                        name="ck_item_compra_volumen_costos"),
        CheckConstraint("(comprado_en IS NULL AND comprado_por IS NULL AND costo_unitario_compra IS NULL) OR "
                        "(comprado_en IS NOT NULL AND comprado_por IS NOT NULL AND cantidad_planificada > 0)",
                        name="ck_item_compra_marca"),
        Index("ix_item_compra_local_presentacion", "local_id", "presentacion_id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    lista_id: Mapped[int] = identifier()
    presentacion_id: Mapped[int] = identifier()
    bebida_nombre: Mapped[str] = mapped_column(VARCHAR(100))
    bebida_marca: Mapped[str] = mapped_column(VARCHAR(100))
    envase: Mapped[str] = mapped_column(VARCHAR(80))
    volumen_envase_ml: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    origen: Mapped[str] = mapped_column(VARCHAR(16))
    cantidad_objetivo: Mapped[int] = identifier()
    stock_observado: Mapped[int] = identifier()
    cantidad_sugerida: Mapped[int] = identifier()
    cantidad_planificada: Mapped[int] = identifier()
    detalle_origen: Mapped[list] = mapped_column(JSON)
    costo_unitario_estimado: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    costo_unitario_compra: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    comprado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6))
    comprado_por: Mapped[int | None] = identifier(ForeignKey("usuario.id", name="fk_item_compra_usuario"))


class RecepcionCompra(Base):
    __tablename__ = "recepcion_compra"
    __table_args__ = (
        UniqueConstraint("local_id", "lista_id", "id", name="uq_recepcion_compra_lista_id"),
        UniqueConstraint("local_id", "lista_id", "clave_idempotencia", name="uq_recepcion_compra_clave"),
        ForeignKeyConstraint(["local_id", "lista_id"], ["lista_compra.local_id", "lista_compra.id"],
                             name="fk_recepcion_compra_lista"),
        Index("ix_recepcion_compra_lista_fecha", "local_id", "lista_id", "confirmado_en", "id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    lista_id: Mapped[int] = identifier()
    confirmado_por: Mapped[int] = identifier(ForeignKey("usuario.id", name="fk_recepcion_compra_usuario"))
    confirmado_en: Mapped[datetime] = timestamp()
    clave_idempotencia: Mapped[str] = mapped_column(VARCHAR(80))
    huella_solicitud: Mapped[str] = mapped_column(CHAR(64))


class ItemRecepcion(Base):
    __tablename__ = "item_recepcion"
    __table_args__ = (
        UniqueConstraint("local_id", "lista_id", "recepcion_id", "item_lista_id", "ubicacion_id",
                         name="uq_item_recepcion_destino"),
        UniqueConstraint("movimiento_stock_id", name="uq_item_recepcion_movimiento"),
        ForeignKeyConstraint(["local_id", "lista_id", "recepcion_id"],
                             ["recepcion_compra.local_id", "recepcion_compra.lista_id", "recepcion_compra.id"],
                             name="fk_item_recepcion_recepcion"),
        ForeignKeyConstraint(["local_id", "lista_id", "item_lista_id"],
                             ["item_lista_compra.local_id", "item_lista_compra.lista_id", "item_lista_compra.id"],
                             name="fk_item_recepcion_compra"),
        ForeignKeyConstraint(["local_id", "ubicacion_id"], ["ubicacion.local_id", "ubicacion.id"],
                             name="fk_item_recepcion_ubicacion"),
        ForeignKeyConstraint(["local_id", "movimiento_stock_id"], ["movimiento_stock.local_id", "movimiento_stock.id"],
                             name="fk_item_recepcion_movimiento"),
        CheckConstraint("cantidad > 0", name="ck_item_recepcion_cantidad"),
        Index("ix_item_recepcion_lista_item", "local_id", "lista_id", "item_lista_id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    lista_id: Mapped[int] = identifier()
    recepcion_id: Mapped[int] = identifier()
    item_lista_id: Mapped[int] = identifier()
    ubicacion_id: Mapped[int] = identifier()
    ubicacion_nombre: Mapped[str] = mapped_column(VARCHAR(100))
    cantidad: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    movimiento_stock_id: Mapped[int] = identifier()
