from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT, CHAR, DATETIME, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        UniqueConstraint("email_normalizado", name="uq_usuario_email_normalizado"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(VARCHAR(254), nullable=False)
    email_normalizado: Mapped[str] = mapped_column(
        VARCHAR(254, charset="utf8mb4", collation="utf8mb4_0900_bin"), nullable=False
    )
    password_hash: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)


class Local(Base):
    __tablename__ = "local"
    __table_args__ = (
        CheckConstraint("tipo IN ('establecimiento', 'privado')", name="ck_local_tipo"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(VARCHAR(150), nullable=False)
    tipo: Mapped[str] = mapped_column(
        VARCHAR(30, charset="utf8mb4", collation="utf8mb4_0900_bin"), nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)


class UsuarioLocal(Base):
    __tablename__ = "usuario_local"
    __table_args__ = (
        UniqueConstraint("usuario_id", "local_id", name="uq_usuario_local_usuario_local"),
        CheckConstraint("rol IN ('dueno', 'encargado')", name="ck_usuario_local_rol"),
        Index("ix_usuario_local_local_id", "local_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("usuario.id", name="fk_usuario_local_usuario"), nullable=False
    )
    local_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("local.id", name="fk_usuario_local_local"), nullable=False
    )
    rol: Mapped[str] = mapped_column(
        VARCHAR(20, charset="utf8mb4", collation="utf8mb4_0900_bin"), nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)


class InvitacionEmpleado(Base):
    __tablename__ = "invitacion_empleado"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_invitacion_empleado_token_hash"),
        Index("ix_invitacion_empleado_local_id", "local_id"),
        Index("ix_invitacion_empleado_creado_por_usuario_id", "creado_por_usuario_id"),
        Index("ix_invitacion_empleado_usado_por_usuario_id", "usado_por_usuario_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    local_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("local.id", name="fk_invitacion_empleado_local"), nullable=False
    )
    creado_por_usuario_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("usuario.id", name="fk_invitacion_empleado_creador"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    vence_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    usado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    revocado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    usado_por_usuario_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("usuario.id", name="fk_invitacion_empleado_receptor"), nullable=True
    )


class SesionUsuario(Base):
    __tablename__ = "sesion_usuario"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_sesion_usuario_token_hash"),
        Index("ix_sesion_usuario_usuario_id", "usuario_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("usuario.id", name="fk_sesion_usuario_usuario"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    ultimo_acceso_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    vence_en: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    revocado_en: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
