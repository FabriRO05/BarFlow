from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, JSON, UniqueConstraint
from sqlalchemy.dialects.mysql import CHAR, DATETIME, INTEGER, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base
from .inventory import INNODB, identifier, timestamp


class SugerenciaIA(Base):
    __tablename__ = "sugerencia_ia"
    __table_args__ = (
        UniqueConstraint("local_id", "id", name="uq_sugerencia_ia_local_id"),
        UniqueConstraint("local_id", "calculo_id", "id", name="uq_sugerencia_ia_calculo_id"),
        UniqueConstraint("local_id", "calculo_id", "version", name="uq_sugerencia_ia_version"),
        UniqueConstraint("local_id", "solicitante_id", "clave_idempotencia", name="uq_sugerencia_ia_clave"),
        ForeignKeyConstraint(["local_id", "calculo_id"], ["calculo_evento.local_id", "calculo_evento.id"],
                             name="fk_sugerencia_ia_calculo"),
        CheckConstraint("version > 0 AND contrato_version > 0", name="ck_sugerencia_ia_version"),
        CheckConstraint(
            "(estado = 'pendiente' AND finalizado_en IS NULL AND motivo_fallback IS NULL AND advertencias IS NULL)"
            " OR (estado = 'lista' AND finalizado_en IS NOT NULL AND motivo_fallback IS NULL AND advertencias IS NOT NULL)"
            " OR (estado = 'fallback' AND finalizado_en IS NOT NULL AND motivo_fallback IS NOT NULL AND advertencias IS NULL)",
            name="ck_sugerencia_ia_estado",
        ),
        Index("ix_sugerencia_ia_pendiente", "local_id", "estado", "vence_en", "id"),
        Index("ix_sugerencia_ia_cuota", "local_id", "solicitante_id", "creado_en", "id"),
        Index("ix_sugerencia_ia_historial", "local_id", "calculo_id", "id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    calculo_id: Mapped[int] = identifier()
    solicitante_id: Mapped[int] = identifier(ForeignKey("usuario.id", name="fk_sugerencia_ia_usuario"))
    version: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    contrato_version: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    modelo: Mapped[str] = mapped_column(VARCHAR(80))
    estado: Mapped[str] = mapped_column(VARCHAR(16))
    clave_idempotencia: Mapped[str] = mapped_column(VARCHAR(80))
    huella_solicitud: Mapped[str] = mapped_column(CHAR(64))
    creado_en: Mapped[datetime] = timestamp()
    vence_en: Mapped[datetime] = timestamp()
    finalizado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6))
    motivo_fallback: Mapped[str | None] = mapped_column(VARCHAR(40))
    advertencias: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))


class ItemSugerenciaIA(Base):
    __tablename__ = "item_sugerencia_ia"
    __table_args__ = (
        UniqueConstraint("local_id", "sugerencia_id", "bebida_id", name="uq_item_sugerencia_ia_bebida"),
        ForeignKeyConstraint(["local_id", "calculo_id", "sugerencia_id"],
                             ["sugerencia_ia.local_id", "sugerencia_ia.calculo_id", "sugerencia_ia.id"],
                             name="fk_item_sugerencia_ia_sugerencia"),
        ForeignKeyConstraint(["local_id", "calculo_id", "bebida_id"],
                             ["necesidad_bebida.local_id", "necesidad_bebida.calculo_id", "necesidad_bebida.bebida_id"],
                             name="fk_item_sugerencia_ia_necesidad"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    calculo_id: Mapped[int] = identifier()
    sugerencia_id: Mapped[int] = identifier()
    bebida_id: Mapped[int] = identifier()
    cantidad_envases: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    justificacion: Mapped[str] = mapped_column(VARCHAR(240))


class FeedbackIA(Base):
    __tablename__ = "feedback_ia"
    __table_args__ = (
        ForeignKeyConstraint(["local_id", "sugerencia_id"], ["sugerencia_ia.local_id", "sugerencia_ia.id"],
                             name="fk_feedback_ia_sugerencia"),
        CheckConstraint(
            "(accion = 'ajustar' AND ajustes IS NOT NULL)"
            " OR (accion IN ('aceptar', 'rechazar') AND ajustes IS NULL)",
            name="ck_feedback_ia_accion",
        ),
        Index("ix_feedback_ia_historial", "local_id", "sugerencia_id", "id"),
        INNODB,
    )

    id: Mapped[int] = identifier(primary_key=True)
    local_id: Mapped[int] = identifier()
    sugerencia_id: Mapped[int] = identifier()
    usuario_id: Mapped[int] = identifier(ForeignKey("usuario.id", name="fk_feedback_ia_usuario"))
    accion: Mapped[str] = mapped_column(VARCHAR(16))
    ajustes: Mapped[list[dict] | None] = mapped_column(JSON(none_as_null=True))
    creado_en: Mapped[datetime] = timestamp()
