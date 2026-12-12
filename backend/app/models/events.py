from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, JSON, Numeric, UniqueConstraint
from sqlalchemy.dialects.mysql import INTEGER, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base
from .inventory import INNODB, identifier, timestamp


class Evento(Base):
    __tablename__ = "evento"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_evento_local_id"),
        CheckConstraint("adultos > 0 AND duracion_minutos > 0", name="ck_evento_parametros"),
        CheckConstraint("consumo IN ('conservador', 'normal', 'generoso')", name="ck_evento_consumo"),
        CheckConstraint("estado IN ('borrador', 'calculado')", name="ck_evento_estado"),
        Index("ix_evento_local_fecha", "local_id", "fecha", "id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier(ForeignKey("local.id", name="fk_evento_local"))
    nombre: Mapped[str] = mapped_column(VARCHAR(150))
    fecha: Mapped[datetime] = timestamp()
    tipo: Mapped[str] = mapped_column(VARCHAR(80))
    adultos: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    duracion_minutos: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    consumo: Mapped[str] = mapped_column(VARCHAR(16))
    estado: Mapped[str] = mapped_column(VARCHAR(16))
    ultima_version: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    creado_en: Mapped[datetime] = timestamp()


class CalculoEvento(Base):
    __tablename__ = "calculo_evento"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_calculo_local_id"),
        UniqueConstraint("local_id", "evento_id", "version", name="uq_calculo_evento_version"),
        ForeignKeyConstraint(["local_id", "evento_id"], ["evento.local_id", "evento.id"], name="fk_calculo_evento"),
        CheckConstraint("version > 0 AND unidades_totales > 0", name="ck_calculo_version_unidades"),
        CheckConstraint("tipo IN ('clasico', 'ajuste')", name="ck_calculo_tipo"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    evento_id: Mapped[int] = identifier()
    version: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    tipo: Mapped[str] = mapped_column(VARCHAR(16))
    parametros: Mapped[dict] = mapped_column(JSON)
    unidades_totales: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    creado_en: Mapped[datetime] = timestamp()


class NecesidadBebida(Base):
    __tablename__ = "necesidad_bebida"
    __table_args__ = (
        UniqueConstraint("local_id", "calculo_id", "bebida_id", name="uq_necesidad_calculo_bebida"),
        ForeignKeyConstraint(
            ["local_id", "calculo_id"], ["calculo_evento.local_id", "calculo_evento.id"], name="fk_necesidad_calculo"
        ),
        ForeignKeyConstraint(
            ["local_id", "bebida_id", "presentacion_id"], ["presentacion.local_id", "presentacion.bebida_id", "presentacion.id"],
            name="fk_necesidad_presentacion",
        ),
        CheckConstraint("porcentaje BETWEEN 0 AND 100", name="ck_necesidad_porcentaje"),
        CheckConstraint("volumen_envase_ml > 0 AND servicio_ml > 0", name="ck_necesidad_volumenes"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    calculo_id: Mapped[int] = identifier()
    bebida_id: Mapped[int] = identifier()
    presentacion_id: Mapped[int] = identifier()
    porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    unidades: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    servicio_ml: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    volumen_total_ml: Mapped[int] = identifier()
    volumen_envase_ml: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    estimada: Mapped[int] = identifier()
    ajustada: Mapped[int | None] = identifier()
    bebida_nombre: Mapped[str] = mapped_column(VARCHAR(100))
    bebida_marca: Mapped[str] = mapped_column(VARCHAR(100))
    envase: Mapped[str] = mapped_column(VARCHAR(80))
    modo_servicio: Mapped[str] = mapped_column(VARCHAR(16))
