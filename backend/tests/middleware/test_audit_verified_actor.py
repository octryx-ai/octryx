"""The generic audit names the actor a route verified (Knowledge MCP, agent gateway, model gateway); a refused or
forged credential stays anonymous."""

# ruff: noqa: F811  (the shared upstream fixtures are imported, then requested by name)
from __future__ import annotations

import uuid

import jwt
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from sqlalchemy import select

import app.middleware.audit.request_audit as audit_module
from app.api.routes.knowledge import mcp_knowledge
from app.models import AuditLog, OAuthGrant, User
from app.services import mcp_knowledge_protocol
from app.services.audit_trail.request_scope import close_request_scope, open_request_scope, record_verified_actor
from app.services.oauth_provider import mint_access_token
from tests.agent_gateway.seat_presence_support import SEAT, _body, _gateway_headers, _seat_headers, _seat_session
from tests.agent_gateway.seat_upstream_support import anthropic  # noqa: F401 - fixture
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.model_gateway.conftest import ALIAS
from tests.model_gateway.inbound_gateway_support import gateway_setup  # noqa: F401 - fixture
from tests.support.mcp_knowledge_support import (
    _initialize_native_mcp,
    _native_mcp_lifespan,
    _native_mcp_session_factory,
    _NativeMcpTestClient,
)

HEARTBEAT = "/api/v1/agent-gateway/sessions/heartbeat"
MCP_TOOL = "/api/v1/mcp/knowledge/tools/knowledge_search"
GOVERNED = "/api/v1/model-gateway/anthropic/v1/messages"
DECODE_FAILURE = "Failed to decode token for audit middleware"


async def _actors(db, path: str) -> list[str]:
    rows = await db.execute(select(AuditLog.user_id).where(
        AuditLog.resource_type == "api", AuditLog.action == f"POST {path}"))
    return list(rows.scalars().all())


async def _mcp_user(db, scopes: tuple[str, ...] = ("knowledge:read",)) -> tuple[str, str]:
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="member")
    grant = OAuthGrant(id=str(uuid.uuid4()), user_id=user_id, client_id="audit-actor-test", scopes=list(scopes),
                       project_ids=[workspace_id])
    db.add(grant)
    await db.commit()
    token, _ = mint_access_token(user_id=user_id, client_id=grant.client_id, grant_id=grant.id,
                                 scopes=list(scopes), resource=None)
    return user_id, token


def _forged(token: str) -> str:
    claims = jwt.decode(token, options={"verify_signature": False})
    return jwt.encode(claims, "not-the-platform-secret-" + "x" * 32, algorithm="HS256")


@pytest.fixture
def governed_tool(monkeypatch):
    # Writes no domain audit event, so the generic row is the request's only one.
    async def run(_db, **_kwargs):
        return {"state": "ok"}

    monkeypatch.setattr(mcp_knowledge, "run_governed_mcp_tool", run)
    monkeypatch.setattr(mcp_knowledge, "run_parity_mcp_tool", run)


@pytest.mark.asyncio
async def test_a_knowledge_mcp_call_is_audited_as_its_oauth_user(client, db, governed_tool, caplog):
    user_id, token = await _mcp_user(db)

    response = await client.post(MCP_TOOL, json={"arguments": {}}, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200, response.text
    assert await _actors(db, MCP_TOOL) == [user_id]
    assert DECODE_FAILURE not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(("case", "status"), [("forged", 401), ("scope", 403), ("inactive", 401)])
async def test_a_refused_knowledge_mcp_call_stays_anonymous(client, db, governed_tool, case, status):
    user_id, token = await _mcp_user(db, ("read",) if case == "scope" else ("knowledge:read",))
    if case == "forged":
        token = _forged(token)
    if case == "inactive":
        (await db.get(User, user_id)).is_active = False
        await db.commit()

    response = await client.post(MCP_TOOL, json={"arguments": {}},
                                 headers={"Authorization": f"Bearer {token}", "X-User-Id": user_id})

    assert response.status_code == status, response.text
    assert await _actors(db, MCP_TOOL) == ["anonymous"]


@pytest.mark.asyncio
@pytest.mark.parametrize("forged", [False, True])
async def test_the_native_mcp_transport_is_audited_as_its_verified_user(client, db, monkeypatch, caplog, forged):
    factory = _native_mcp_session_factory(db)
    monkeypatch.setattr(mcp_knowledge_protocol, "async_session_factory", factory)
    monkeypatch.setattr(audit_module, "async_session_factory", factory)
    user_id, token = await _mcp_user(db)
    protocol_app = mcp_knowledge_protocol.create_knowledge_mcp_protocol_app()
    outer = FastAPI()
    outer.state.async_session_factory = factory
    outer.middleware("http")(audit_module.audit_middleware)
    outer.mount("/protocol", protocol_app)
    before = set((await db.execute(select(AuditLog.id))).scalars().all())

    async with _native_mcp_lifespan(protocol_app), _NativeMcpTestClient(
        transport=ASGITransport(app=outer), base_url="http://localhost:8000/protocol", token=token,
    ) as native:
        if forged:
            refused = await native.post("/mcp", json={}, headers={"Authorization": f"Bearer {_forged(token)}"})
            assert refused.status_code == 401
        else:
            await _initialize_native_mcp(native)

    rows = (await db.execute(select(AuditLog.id, AuditLog.user_id).where(AuditLog.resource_type == "api"))).all()
    assert {actor for row_id, actor in rows if row_id not in before} == {"anonymous" if forged else user_id}
    assert (DECODE_FAILURE in caplog.text) is forged


@pytest.mark.asyncio
async def test_agent_and_seat_gateway_calls_are_audited_as_their_user(client, db, anthropic, caplog):
    _workspace_id, user_id, gateway, credential = await _seat_session(client, db)

    heartbeat = await client.post(HEARTBEAT, headers=gateway)
    seat = await client.post(SEAT, json=_body(), headers=_seat_headers(gateway, credential))

    assert (heartbeat.status_code, seat.status_code) == (200, 200)
    assert await _actors(db, HEARTBEAT) == [user_id]
    assert await _actors(db, SEAT) == [user_id]
    assert DECODE_FAILURE not in caplog.text


@pytest.mark.asyncio
async def test_a_governed_model_call_is_audited_as_its_user(client, db, gateway_setup, caplog):
    _fake, build = gateway_setup
    headers = await build()
    admin_id = (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()
    body = {"model": ALIAS, "max_tokens": 64, "stream": True, "messages": [{"role": "user", "content": "Run it."}]}

    response = await client.post(GOVERNED, json=body, headers=headers)

    assert response.status_code == 200, response.text
    assert await _actors(db, GOVERNED) == [admin_id]
    assert DECODE_FAILURE not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("path", [HEARTBEAT, GOVERNED])
@pytest.mark.parametrize(("case", "status"), [("forged", 401), ("other_workspace", 403)])
async def test_a_refused_gateway_login_stays_anonymous(client, db, path, case, status):
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="member")
    headers = await _gateway_headers(db, user_id, workspace_id)
    if case == "forged":
        headers["authorization"] = f"Bearer {_forged(headers['authorization'].removeprefix('Bearer '))}"
    else:
        headers["x-octryx-workspace"] = str(uuid.uuid4())

    response = await client.post(path, json=_body(), headers={**headers, "x-user-id": user_id})

    assert response.status_code == status, response.text
    assert await _actors(db, path) == ["anonymous"]


@pytest.mark.asyncio
async def test_an_invalid_seat_credential_stays_anonymous(client, db, anthropic):
    _workspace_id, _user_id, gateway, _credential = await _seat_session(client, db)

    response = await client.post(SEAT, json=_body(), headers=_seat_headers(gateway, "x" * 43))

    assert response.status_code == 401
    assert await _actors(db, SEAT) == ["anonymous"]
    assert anthropic.requests == []


def test_a_verified_actor_belongs_to_one_request():
    first = open_request_scope()
    record_verified_actor("user-1")
    close_request_scope()
    record_verified_actor("user-2")  # outside a request: nothing to name
    second = open_request_scope()
    close_request_scope()

    assert (first["verified_actor"], second["verified_actor"]) == ("user-1", None)
