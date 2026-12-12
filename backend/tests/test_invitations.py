from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event, Lock
from unittest.mock import Mock
from urllib.parse import urlsplit

import pymysql
import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError

from backend.app.models import InvitacionEmpleado, Local
from backend.app.repositories.auth import AuthRepository
from backend.app.services import auth, auth_limits, invitations
from test_auth import NOW, ORIGIN, client_and_repo, csrf_headers, forbid_database, session_fixture

PATH = "/api/locals/7/invitations"
REVOKE = f"{PATH}/11/revoke"
PREVIEW = "/api/invitations/preview"
ACCEPT = "/api/invitations/accept"
LOCAL = Local(id=7, nombre="Patio", tipo="privado")


@pytest.fixture
def invite_flow(client_and_repo):
    client, repo = client_and_repo
    active = session_fixture(client, repo)
    rows = []
    repo.local_by_id.return_value = LOCAL

    def membership(user_id, local_id, **kwargs):
        return [(LOCAL, "dueno")] if (user_id, local_id) == (4, 7) else []

    def add(invitation):
        invitation.id = 11 + len(rows)
        rows.append(invitation)

    def recent(local_id, cutoff, limit):
        return [row.creado_en for row in reversed(rows)
                if row.local_id == local_id and row.creado_en > cutoff][:limit]

    repo.memberships.side_effect = membership
    repo.add_invitation.side_effect = add
    repo.recent_invitation_times.side_effect = recent
    repo.invitations.side_effect = lambda local_id: [row for row in rows if row.local_id == local_id]
    repo.invitation_by_hash.side_effect = lambda digest, **kwargs: next(
        (row for row in rows if row.token_hash == digest), None
    )
    repo.invitation_for_revocation.side_effect = lambda local_id, row_id: next(
        (row for row in rows if row.local_id == local_id and row.id == row_id), None
    )
    return client, repo, active, rows


def issue(client, path=PATH):
    response = client.post(path, headers=csrf_headers(client))
    assert response.status_code == 201
    link = urlsplit(response.json["enlace"])
    assert (link.scheme, link.netloc, link.path, link.query) == ("http", "127.0.0.1:5173", "/", "")
    key, token = link.fragment.split("=", 1)
    assert key == "invitacion" and auth.OPAQUE_TOKEN.fullmatch(token)
    assert response.headers["Cache-Control"] == "no-store"
    return token


def test_issue_preview_accept_and_reuse_without_exposure(invite_flow, caplog):
    client, repo, active, rows = invite_flow
    token = issue(client)
    row = rows[0]
    assert row.token_hash == auth.hash_token(token)
    assert row.creado_por_usuario_id == 4
    assert row.vence_en - row.creado_en == timedelta(hours=48)
    repo.memberships.assert_called_once_with(4, 7, lock=True)
    assert client.get(PATH).json["invitations"][0]["estado"] == "pendiente"

    guest = client.application.test_client()
    preview = guest.post(PREVIEW, headers=csrf_headers(guest), json={"token": token})
    assert preview.status_code == 200
    assert preview.json == {"invitation": {"local": {"nombre": "Patio"}, "vence_en": invitations.utc_iso(row.vence_en)}}
    assert guest.post(ACCEPT, headers=csrf_headers(guest), json={"token": token}).status_code == 401

    active.usuario_id = 9
    accepted = client.post(ACCEPT, headers=csrf_headers(client), json={"token": token})
    assert accepted.status_code == 201
    assert accepted.json["local"]["rol"] == "encargado"
    repo.invitation_by_hash.assert_called_with(row.token_hash, lock=True)
    repo.add_employee.assert_called_once_with(9, 7, NOW)
    assert (row.usado_en, row.usado_por_usuario_id) == (NOW, 9)

    again = client.post(ACCEPT, headers=csrf_headers(client), json={"token": token})
    assert again.status_code == 404
    active.usuario_id = 4
    listing = client.get(PATH)
    assert listing.json["invitations"][0]["estado"] == "utilizada"
    for response in (preview, accepted, again, listing):
        assert response.headers["Cache-Control"] == "no-store"
        assert token not in response.get_data(as_text=True)
        assert row.token_hash not in response.get_data(as_text=True)
    assert token not in caplog.text
    assert repo.add_employee.call_count == 1


@pytest.mark.parametrize("state", ["vencida", "revocada", "invalida"])
def test_unavailable_invitations_share_safe_error(invite_flow, monkeypatch, state):
    client, repo, active, rows = invite_flow
    token = issue(client)
    if state == "vencida":
        monkeypatch.setattr(auth, "utc_now", lambda: rows[0].vence_en)
        active.vence_en = rows[0].vence_en + timedelta(hours=1)
        active.ultimo_acceso_en = rows[0].vence_en
    if state == "revocada":
        for _ in range(2):
            response = client.post(REVOKE, headers=csrf_headers(client))
            assert response.status_code == 200
            assert response.json["invitation"]["estado"] == "revocada"
            assert token not in response.get_data(as_text=True)
    if state == "invalida":
        token = "inválido"
    active.usuario_id = 9
    for path in (PREVIEW, ACCEPT):
        response = client.post(path, headers=csrf_headers(client), json={"token": token})
        assert (response.status_code, response.json) == (404, {"error": "Invitación no disponible."})
    repo.add_employee.assert_not_called()
    assert rows[0].usado_en is None


def test_owner_permissions_and_local_scope(invite_flow):
    client, repo, active, rows = invite_flow
    issue(client)
    repo.memberships.side_effect = None
    repo.memberships.return_value = [(LOCAL, "encargado")]
    assert client.get(PATH).status_code == 403
    assert client.post(PATH, headers=csrf_headers(client)).status_code == 403
    assert client.post(REVOKE, headers=csrf_headers(client)).status_code == 403
    repo.memberships.return_value = []
    assert client.get(PATH).status_code == 404
    assert client.post(REVOKE, headers=csrf_headers(client)).status_code == 404
    other = Local(id=8, nombre="Otro", tipo="privado")
    repo.memberships.return_value = [(other, "dueno")]
    assert client.get("/api/locals/8/invitations").json == {"invitations": []}
    assert client.post("/api/locals/8/invitations/11/revoke", headers=csrf_headers(client)).status_code == 404
    assert rows[0].revocado_en is None
    repo.invitation_for_revocation.assert_called_once_with(8, 11)


@pytest.mark.parametrize("existing", ["dueno", "encargado", "duplicate_sql"])
def test_existing_membership_leaves_invitation_pending(invite_flow, existing):
    client, repo, active, rows = invite_flow
    token = issue(client)
    repo.memberships.side_effect = None
    if existing == "duplicate_sql":
        repo.memberships.return_value = []
        repo.add_employee.side_effect = IntegrityError(None, None, pymysql.err.IntegrityError(1062, "simulado"))
    else:
        repo.memberships.return_value = [(LOCAL, existing)]
    assert client.post(ACCEPT, headers=csrf_headers(client), json={"token": token}).status_code == 409
    assert rows[0].usado_en is None and rows[0].usado_por_usuario_id is None
    assert repo.add_employee.call_count == (1 if existing == "duplicate_sql" else 0)


def test_error_response_and_log_hide_invitation_credentials(invite_flow, caplog):
    client, repo, active, rows = invite_flow
    token = issue(client)
    digest = rows[0].token_hash
    repo.invitation_by_hash.side_effect = RuntimeError(f"{token} {digest}")
    response = client.post(PREVIEW, headers=csrf_headers(client), json={"token": token})
    assert response.status_code == 500
    assert "Error inesperado en la API (RuntimeError)" in caplog.text
    for value in (token, digest):
        assert value not in response.get_data(as_text=True)
        assert value not in caplog.text


@pytest.mark.parametrize("path", [PATH, REVOKE, PREVIEW, ACCEPT])
def test_csrf_transport_and_no_cors(invite_flow, path):
    client, repo, active, rows = invite_flow
    authorized = csrf_headers(client)
    for headers in (
        {"Origin": ORIGIN},
        {"Origin": ORIGIN, "X-CSRF-Token": "0" * 64},
        authorized | {"Origin": "https://otro.example"},
        authorized | {"Sec-Fetch-Site": "cross-site"},
    ):
        response = client.post(path, headers=headers, json={})
        assert response.status_code == 403
        assert "Access-Control-Allow-Origin" not in response.headers
    assert not rows
    repo.invitation_by_hash.assert_not_called()
    repo.invitation_for_revocation.assert_not_called()


def test_durable_limit_keeps_revoked_rows_and_recovers_at_boundary(invite_flow, monkeypatch):
    client, repo, active, rows = invite_flow
    for _ in range(5):
        issue(client)
    assert client.post(REVOKE, headers=csrf_headers(client)).status_code == 200
    blocked = client.post(PATH, headers=csrf_headers(client) | {"X-Forwarded-For": "192.0.2.2"})
    assert (blocked.status_code, blocked.headers["Retry-After"]) == (429, "900")
    assert len(rows) == 5
    monkeypatch.setattr(auth, "utc_now", lambda: NOW + timedelta(minutes=15))
    issue(client)
    assert len(rows) == 6


def test_source_limit_covers_different_locals_and_ignores_forwarded_address(invite_flow, monkeypatch):
    client, repo, active, rows = invite_flow
    monkeypatch.setattr(auth_limits, "monotonic", lambda: 10.0)
    repo.memberships.side_effect = None
    repo.memberships.return_value = [(LOCAL, "dueno")]
    for local_id in range(10, 20):
        issue(client, f"/api/locals/{local_id}/invitations")
    blocked = client.post(
        "/api/locals/20/invitations", headers=csrf_headers(client) | {"X-Forwarded-For": "192.0.2.8"}
    )
    assert (blocked.status_code, blocked.headers["Retry-After"]) == (429, "900")
    assert len(rows) == 10


def test_repository_compiles_invitation_and_local_locking_queries():
    database = Mock()
    database.execute.return_value = []
    repo = AuthRepository(database)
    repo.invitation_by_hash("a" * 64, lock=True)
    lookup = database.scalar.call_args.args[0].compile(dialect=mysql.dialect())
    assert "invitacion_empleado.token_hash = %s" in str(lookup)
    assert str(lookup).endswith("FOR UPDATE")
    repo.invitation_for_revocation(7, 11)
    revocation = database.scalar.call_args.args[0].compile(dialect=mysql.dialect())
    assert "invitacion_empleado.local_id = %s AND invitacion_empleado.id = %s" in str(revocation)
    assert str(revocation).endswith("FOR UPDATE")
    repo.memberships(4, 7, lock=True)
    membership = database.execute.call_args.args[0].compile(dialect=mysql.dialect())
    assert str(membership).endswith("FOR UPDATE")


def test_concurrent_acceptance_has_only_one_winner(monkeypatch):
    monkeypatch.setattr(auth, "utc_now", lambda: NOW)
    row = InvitacionEmpleado(local_id=7, vence_en=NOW + timedelta(hours=1))
    row_lock = Lock()
    first_writing = Event()
    second_waiting = Event()
    members = []

    def accept(user_id):
        repo = Mock(spec=AuthRepository)
        repo.memberships.return_value = []
        repo.local_by_id.return_value = LOCAL

        def lock_invitation(digest, *, lock: bool):
            assert lock is True and digest == auth.hash_token("A" * 43)
            if user_id == 10:
                second_waiting.set()
            row_lock.acquire()
            return row

        def add_employee(*args):
            if user_id == 9:
                first_writing.set()
                assert second_waiting.wait(5)
            members.append(args)

        repo.invitation_by_hash.side_effect = lock_invitation
        repo.add_employee.side_effect = add_employee
        try:
            invitations.accept(repo, user_id, "A" * 43)
            return 201
        except auth.AuthError as error:
            return error.status
        finally:
            row_lock.release()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(accept, 9)
        assert first_writing.wait(5)
        second = executor.submit(accept, 10)
        assert (first.result(timeout=5), second.result(timeout=5)) == (201, 404)
    assert members == [(9, 7, NOW)]
    assert row.usado_por_usuario_id == 9
