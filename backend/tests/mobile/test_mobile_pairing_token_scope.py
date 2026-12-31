"""Phone token scope: the phone sees only its own usage and phone surfaces, and its tokens are never web access tokens."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from tests.devices.device_support import user_named
from tests.mobile.mobile_pairing_support import _cookie_header, _paired_phone


@pytest.mark.asyncio
async def test_usage_is_the_users_own_and_only_in_their_workspaces(client, db):
    from app.models import UserProject
    from tests.knowledge_evidence_seed_support import seed_workspace

    user, _mac, claimed = await _paired_phone(client, db)
    workspace_id = await seed_workspace(db)
    db.add(UserProject(user_id=user.id, project_id=workspace_id, role="member"))
    await db.flush()
    cookie = _cookie_header(claimed)
    usage = await client.get(f"/api/v1/mobile/usage?workspace_id={workspace_id}", headers={"cookie": cookie})
    assert usage.status_code == 200, usage.text
    assert set(usage.json()) == {"state", "reason", "workspace_id", "limit_usd", "spent_usd", "resets_at",
                                 "seat_allowance", "codex_seat_allowance"}
    foreign = await client.get("/api/v1/mobile/usage?workspace_id=not-mine", headers={"cookie": cookie})
    assert foreign.status_code == 404


# --- the phone's token reaches only the phone app's surfaces --------------------------------------------------


@pytest.mark.asyncio
async def test_a_phone_token_reaches_only_the_phone_surfaces(client, db, auth_headers):
    from app.models import Role, UserRole

    user, _mac, claimed = await _paired_phone(client, db)
    admin_role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
    db.add(UserRole(user_id=user.id, role_id=admin_role.id))  # even an admin's phone is no admin surface
    await db.flush()
    cookie = {"cookie": _cookie_header(claimed)}
    assert (await client.get("/api/v1/devices", headers=cookie)).status_code == 200
    assert (await client.get("/api/v1/mobile/devices", headers=cookie)).status_code == 200
    for path in ("/api/v1/admin/devices/login-validity", "/api/v1/auth/me", "/api/v1/sessions"):
        assert (await client.get(path, headers=cookie)).status_code == 401, path


@pytest.mark.asyncio
async def test_a_phone_reaches_the_session_pool_list_take_and_hand_in_but_no_other_handover_route(client, db):
    _user, _mac, claimed = await _paired_phone(client, db, "pool-phone")
    cookie = {"cookie": _cookie_header(claimed)}
    listed = await client.get("/api/v1/session-handovers/pool", headers=cookie)
    assert listed.status_code == 200 and listed.json()["entries"] == []
    # Reached, then refused by the route's own checks (an unknown entry, a session that is not the person's).
    taken = await client.post("/api/v1/session-handovers/unknown-entry/accept", headers=cookie, json={})
    handed = await client.post("/api/v1/session-handovers", headers=cookie, json={"session_id": "unknown-session"})
    assert taken.status_code not in (401, 403) and handed.status_code not in (401, 403), (taken.text, handed.text)
    for method, path in (("GET", "/api/v1/session-handovers"), ("POST", "/api/v1/session-handovers/x/decline")):
        assert (await client.request(method, path, headers=cookie, json={})).status_code == 401, path


@pytest.mark.asyncio
async def test_from_the_phone_a_session_goes_only_into_the_pool_never_to_a_named_person_or_as_a_run(client, db):
    from app.models import Session

    user, _mac, claimed = await _paired_phone(client, db, "pool-hander")
    colleague = await user_named(db, "pool-colleague")
    thread = Session(user_id=user.id, agent_type="diagnosis", metadata_={})
    db.add(thread)
    await db.flush()
    cookie = {"cookie": _cookie_header(claimed)}
    for body in ({"session_id": thread.id, "to_user_id": colleague.id}, {"run_id": "some-run"}):
        refused = await client.post("/api/v1/session-handovers", headers=cookie, json=body)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (403, "phone_pool_only"), body


@pytest.mark.asyncio
async def test_a_session_stream_token_is_never_a_web_access_token(client, db):
    from fastapi import HTTPException

    from app.services.auth.service import decode_token
    from app.services.auth.tokens import create_session_stream_token

    user = await user_named(db, "stream-user")
    token = create_session_stream_token(user_id=user.id, session_id="s-1")
    with pytest.raises(HTTPException):
        decode_token(token)
    assert (await client.get("/api/v1/devices", headers={"Authorization": f"Bearer {token}"})).status_code == 401


@pytest.mark.asyncio
async def test_only_callers_that_check_the_phone_accept_its_token(client, db):
    from fastapi import HTTPException

    from app.services.auth.service import decode_token
    from app.services.auth.tokens import verify_ws_token
    from app.services.mobile.session import mint_mobile_access_token

    user = await user_named(db, "phone-user")
    token = mint_mobile_access_token(user_id=user.id, device_id="mob_x")
    with pytest.raises(HTTPException):
        decode_token(token)  # WebSockets, OAuth consent, the board: never a phone
    assert decode_token(token, allow_phone=True) == user.id
    from app.exceptions.api import AuthenticationError

    with pytest.raises(AuthenticationError):
        await verify_ws_token(token)
    from starlette.requests import Request

    from app.web.cookie_principal import principal_id_from_request

    request = Request({"type": "http", "method": "GET", "path": "/oauth/authorize", "headers": [
        (b"cookie", f"access_token={token}".encode())], "query_string": b""})
    assert principal_id_from_request(request) is None
