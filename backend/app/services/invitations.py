import secrets
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Callable

from sqlalchemy.exc import IntegrityError

from ..models import InvitacionEmpleado
from ..repositories.auth import AuthRepository
from . import auth

ISSUE_WINDOW = timedelta(minutes=15)
ISSUE_LIMIT = 5
LIFETIME = timedelta(hours=48)


def require_owner(repo: AuthRepository, user_id: int, local_id: int, *, lock: bool = False) -> None:
    matches = repo.memberships(user_id, local_id, lock=lock) if 0 < local_id < 2**64 else []
    if not matches:
        raise auth.AuthError(404, "Local no disponible.")
    if matches[0][1] != "dueno":
        raise auth.AuthError(403, "Solo el dueño puede gestionar las invitaciones.")


def status(invitation: InvitacionEmpleado, now: datetime) -> str:
    if invitation.usado_en is not None:
        return "utilizada"
    if invitation.revocado_en is not None:
        return "revocada"
    return "vencida" if now >= invitation.vence_en else "pendiente"


def utc_iso(value: datetime) -> str:
    return value.replace(tzinfo=UTC).isoformat(timespec="milliseconds")


def invitation_data(invitation: InvitacionEmpleado, now: datetime) -> dict:
    return {
        "id": str(invitation.id),
        "estado": status(invitation, now),
        "creado_en": utc_iso(invitation.creado_en),
        "vence_en": utc_iso(invitation.vence_en),
        "usado_en": utc_iso(invitation.usado_en) if invitation.usado_en is not None else None,
        "revocado_en": utc_iso(invitation.revocado_en) if invitation.revocado_en is not None else None,
        "usado_por_usuario_id": (
            str(invitation.usado_por_usuario_id) if invitation.usado_por_usuario_id is not None else None
        ),
    }


def issue(
    repo: AuthRepository, user_id: int, local_id: int, check_source: Callable[[], None]
) -> tuple[dict, str]:
    # El bloqueo del local precede a la primera lectura consistente de la transacción.
    require_owner(repo, user_id, local_id, lock=True)
    now = auth.utc_now()
    recent = repo.recent_invitation_times(local_id, now - ISSUE_WINDOW, ISSUE_LIMIT)
    if len(recent) == ISSUE_LIMIT:
        delay = ceil((recent[-1] + ISSUE_WINDOW - now).total_seconds())
        raise auth.AuthError(429, "Alcanzaste el límite de invitaciones del local.", retry_after=delay)
    check_source()
    token = secrets.token_urlsafe(32)
    invitation = InvitacionEmpleado(
        local_id=local_id, creado_por_usuario_id=user_id, token_hash=auth.hash_token(token),
        creado_en=now, vence_en=now + LIFETIME,
    )
    repo.add_invitation(invitation)
    return invitation_data(invitation, now), token


def list_for_owner(repo: AuthRepository, user_id: int, local_id: int) -> list[dict]:
    require_owner(repo, user_id, local_id)
    now = auth.utc_now()
    return [invitation_data(invitation, now) for invitation in repo.invitations(local_id)]


def revoke(repo: AuthRepository, user_id: int, local_id: int, invitation_id: int) -> dict:
    require_owner(repo, user_id, local_id)
    invitation = repo.invitation_for_revocation(local_id, invitation_id) if 0 < invitation_id < 2**64 else None
    if invitation is None:
        raise auth.AuthError(404, "Invitación no disponible.")
    now = auth.utc_now()
    if invitation.revocado_en is not None:
        return invitation_data(invitation, now)
    if status(invitation, now) != "pendiente":
        raise auth.AuthError(409, "La invitación ya no está pendiente.")
    invitation.revocado_en = now
    return invitation_data(invitation, now)


def pending_invitation(
    repo: AuthRepository, token: object, *, lock: bool = False
) -> tuple[InvitacionEmpleado, datetime]:
    invitation = None
    if isinstance(token, str) and auth.OPAQUE_TOKEN.fullmatch(token):
        invitation = repo.invitation_by_hash(auth.hash_token(token), lock=lock)
    now = auth.utc_now()
    if invitation is None or status(invitation, now) != "pendiente":
        raise auth.AuthError(404, "Invitación no disponible.")
    return invitation, now


def preview(repo: AuthRepository, token: object) -> dict:
    invitation, _ = pending_invitation(repo, token)
    local = repo.local_by_id(invitation.local_id)
    return {"local": {"nombre": local.nombre}, "vence_en": utc_iso(invitation.vence_en)}


def accept(repo: AuthRepository, user_id: int, token: object) -> dict:
    invitation, now = pending_invitation(repo, token, lock=True)
    existing = auth.AuthError(409, "Ya tenés una membresía en este local.")
    if repo.memberships(user_id, invitation.local_id):
        raise existing
    try:
        repo.add_employee(user_id, invitation.local_id, now)
    except IntegrityError as error:
        # Dos invitaciones distintas pueden competir por la misma membresía.
        if getattr(error.orig, "args", ())[:1] == (1062,):
            raise existing from None
        raise
    invitation.usado_en = now
    invitation.usado_por_usuario_id = user_id
    return auth.local_data(repo.local_by_id(invitation.local_id), "encargado")
