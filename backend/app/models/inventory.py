from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, Numeric, UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, INTEGER, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

INNODB = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def identifier(*args, **kwargs):
    return mapped_column(BIGINT(unsigned=True), *args, **kwargs)


def timestamp():
    return mapped_column(DATETIME(fsp=6), nullable=False)


class BebidaBase(Base):
    __tablename__ = "bebida_base"
    __table_args__ = (
        UniqueConstraint("nombre", "marca", "categoria", name="uq_bebida_base_identidad"),
        CheckConstraint("grado_alcoholico BETWEEN 0 AND 100", name="ck_bebida_base_grado"),
        CheckConstraint("servicio_ml > 0", name="ck_bebida_base_servicio"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    nombre: Mapped[str] = mapped_column(VARCHAR(100))
    marca: Mapped[str] = mapped_column(VARCHAR(100))
    categoria: Mapped[str] = mapped_column(VARCHAR(80))
    grado_alcoholico: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    servicio_ml: Mapped[int | None] = mapped_column(INTEGER(unsigned=True))


class PresentacionBase(Base):
    __tablename__ = "presentacion_base"
    __table_args__ = (
        UniqueConstraint("bebida_base_id", "envase", "volumen_ml", name="uq_presentacion_base_formato"),
        CheckConstraint("volumen_ml > 0", name="ck_presentacion_base_volumen"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    bebida_base_id: Mapped[int] = identifier(ForeignKey("bebida_base.id", name="fk_presentacion_base_bebida"))
    envase: Mapped[str] = mapped_column(VARCHAR(80))
    volumen_ml: Mapped[int] = mapped_column(INTEGER(unsigned=True))


class Bebida(Base):
    __tablename__ = "bebida"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_bebida_local_id"),
        UniqueConstraint("local_id", "bebida_base_id", name="uq_bebida_local_origen"),
        CheckConstraint("grado_alcoholico BETWEEN 0 AND 100", name="ck_bebida_grado"),
        CheckConstraint("servicio_ml > 0", name="ck_bebida_servicio"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier(ForeignKey("local.id", name="fk_bebida_local"))
    bebida_base_id: Mapped[int | None] = identifier(ForeignKey("bebida_base.id", name="fk_bebida_origen"))
    nombre: Mapped[str] = mapped_column(VARCHAR(100))
    marca: Mapped[str] = mapped_column(VARCHAR(100))
    categoria: Mapped[str] = mapped_column(VARCHAR(80))
    grado_alcoholico: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    servicio_ml: Mapped[int | None] = mapped_column(INTEGER(unsigned=True))
    creado_en: Mapped[datetime] = timestamp()


class Presentacion(Base):
    __tablename__ = "presentacion"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_presentacion_local_id"),
        UniqueConstraint("local_id", "bebida_id", "id", name="uq_presentacion_local_bebida_id"),
        UniqueConstraint("local_id", "bebida_id", "envase", "volumen_ml", name="uq_presentacion_formato"),
        UniqueConstraint("local_id", "presentacion_base_id", name="uq_presentacion_local_origen"),
        ForeignKeyConstraint(["local_id", "bebida_id"], ["bebida.local_id", "bebida.id"], name="fk_presentacion_bebida"),
        CheckConstraint("volumen_ml > 0", name="ck_presentacion_volumen"),
        CheckConstraint("costo >= 0", name="ck_presentacion_costo"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    bebida_id: Mapped[int] = identifier()
    presentacion_base_id: Mapped[int | None] = identifier(
        ForeignKey("presentacion_base.id", name="fk_presentacion_origen")
    )
    envase: Mapped[str] = mapped_column(VARCHAR(80))
    volumen_ml: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    costo: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    creado_en: Mapped[datetime] = timestamp()


class Ubicacion(Base):
    __tablename__ = "ubicacion"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_ubicacion_local_id"),
        UniqueConstraint("local_id", "nombre", name="uq_ubicacion_nombre"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier(ForeignKey("local.id", name="fk_ubicacion_local"))
    nombre: Mapped[str] = mapped_column(VARCHAR(100))
    creado_en: Mapped[datetime] = timestamp()


class ItemStock(Base):
    __tablename__ = "item_stock"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_item_stock_local_id"),
        UniqueConstraint("local_id", "presentacion_id", "ubicacion_id", name="uq_item_stock_dimensiones"),
        ForeignKeyConstraint(
            ["local_id", "presentacion_id"], ["presentacion.local_id", "presentacion.id"], name="fk_item_stock_presentacion"
        ),
        ForeignKeyConstraint(
            ["local_id", "ubicacion_id"], ["ubicacion.local_id", "ubicacion.id"], name="fk_item_stock_ubicacion"
        ),
        Index("ix_item_stock_local_ubicacion", "local_id", "ubicacion_id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    presentacion_id: Mapped[int] = identifier()
    ubicacion_id: Mapped[int] = identifier()
    cantidad: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    minimo: Mapped[int] = mapped_column(INTEGER(unsigned=True))


class MovimientoStock(Base):
    __tablename__ = "movimiento_stock"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_movimiento_stock_local_id"),
        ForeignKeyConstraint(
            ["local_id", "item_stock_id"], ["item_stock.local_id", "item_stock.id"], name="fk_movimiento_stock_item"
        ),
        CheckConstraint(
            "(tipo = 'entrada' AND delta > 0) OR (tipo = 'salida' AND delta < 0) OR (tipo = 'ajuste' AND delta <> 0)",
            name="ck_movimiento_stock_tipo_delta",
        ),
        CheckConstraint("cantidad_anterior + delta = cantidad_resultante", name="ck_movimiento_stock_balance"),
        Index("ix_movimiento_stock_local_fecha", "local_id", "creado_en", "id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    item_stock_id: Mapped[int] = identifier()
    usuario_id: Mapped[int] = identifier(ForeignKey("usuario.id", name="fk_movimiento_stock_usuario"))
    tipo: Mapped[str] = mapped_column(VARCHAR(16))
    delta: Mapped[int] = mapped_column(BIGINT())
    cantidad_anterior: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    cantidad_resultante: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    motivo: Mapped[str] = mapped_column(VARCHAR(255))
    creado_en: Mapped[datetime] = timestamp()
