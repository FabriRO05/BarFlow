from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Local, SesionUsuario, Usuario, UsuarioLocal


class AuthRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def user_by_email(self, email: str) -> Usuario | None:
        return self.db.scalar(select(Usuario).where(Usuario.email_normalizado == email))

    def add_user(self, user: Usuario) -> None:
        with self.db.begin_nested():
            self.db.add(user)
            self.db.flush()

    def user_by_id(self, user_id: int) -> Usuario:
        return self.db.scalars(select(Usuario).where(Usuario.id == user_id)).one()

    def session_for_update(self, token_hash: str) -> SesionUsuario | None:
        statement = select(SesionUsuario).where(SesionUsuario.token_hash == token_hash).with_for_update()
        return self.db.scalar(statement)

    def add_session(self, session: SesionUsuario) -> None:
        self.db.add(session)

    def add_local_with_owner(self, local: Local, user_id: int, now: datetime) -> None:
        self.db.add(local)
        self.db.flush()
        self.db.add(UsuarioLocal(usuario_id=user_id, local_id=local.id, rol="dueno", creado_en=now))

    def memberships(self, user_id: int, local_id: int | None = None) -> list[tuple[Local, str]]:
        statement = (
            select(Local, UsuarioLocal.rol)
            .join(UsuarioLocal, UsuarioLocal.local_id == Local.id)
            .where(UsuarioLocal.usuario_id == user_id, UsuarioLocal.rol.in_(("dueno", "encargado")))
            .order_by(Local.id)
        )
        if local_id is not None:
            statement = statement.where(Local.id == local_id)
        return [(local, role) for local, role in self.db.execute(statement)]
