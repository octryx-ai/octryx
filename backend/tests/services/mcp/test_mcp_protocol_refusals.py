"""The MCP handshake is served, an unusable message is refused, and each HTTP 400 logs a reason without its contents."""

import json
import logging
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient
from mcp.server.fastmcp import FastMCP
from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS
from sqlalchemy import select

from app.models import User
from app.services import mcp_knowledge_protocol
from app.services.mcp_protocol_refusals import guarded_transport_app
from tests.mcp_native_support import native_token, session_factory

LOGGER = "app.services.mcp_protocol_refusals"
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
NEWER_VERSION = "2099-01-01"
MARKER = "private-marker"


@asynccontextmanager
async def _serve(app):
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8000") as client:
            yield client


def _echo_app(calls: list[str]):
    server = FastMCP("test", stateless_http=True, json_response=True)

    @server.tool()
    def echo(text: str) -> str:
        calls.append(text)
        return text

    return guarded_transport_app(server)


def _rpc(method: str, *, params: dict | None = None, **fields) -> dict:
    return {"jsonrpc": "2.0", "method": method, "params": params or {}, **fields}


def _initialize(version: str) -> dict:
    client_info = {"name": "test-client", "version": "1"}
    return _rpc("initialize", id=1,
                params={"protocolVersion": version, "capabilities": {}, "clientInfo": client_info})


def _refusals(caplog) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == LOGGER]


@pytest.fixture(autouse=True)
def _capture(caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)


@pytest.mark.asyncio
@pytest.mark.parametrize("version", SUPPORTED_PROTOCOL_VERSIONS)
async def test_the_handshake_of_each_supported_version_has_no_400(version, caplog):
    async with _serve(_echo_app([])) as client:
        opened = await client.post("/mcp", json=_initialize(version), headers=HEADERS)
        assert opened.status_code == 200, opened.text
        assert opened.json()["result"]["protocolVersion"] == version
        headers = {**HEADERS, "MCP-Protocol-Version": version}
        notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        initialized = await client.post("/mcp", json=notification, headers=headers)
        assert (initialized.status_code, initialized.content) == (202, b"")
        listed = await client.post("/mcp", json=_rpc("tools/list", id=2), headers=headers)
        assert [tool["name"] for tool in listed.json()["result"]["tools"]] == ["echo"]
    assert _refusals(caplog) == []


@pytest.mark.asyncio
async def test_initialize_with_a_newer_version_negotiates_down(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER)
    headers = {**HEADERS, "MCP-Protocol-Version": NEWER_VERSION}
    async with _serve(_echo_app([])) as client:
        opened = await client.post("/mcp", json=_initialize(NEWER_VERSION), headers=headers)
    assert opened.status_code == 200, opened.text
    assert opened.json()["result"]["protocolVersion"] == max(SUPPORTED_PROTOCOL_VERSIONS)
    assert _refusals(caplog) == []


@pytest.mark.asyncio
async def test_a_newer_discovery_probe_is_refused_and_the_client_can_then_initialize(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER)
    headers = {**HEADERS, "MCP-Protocol-Version": NEWER_VERSION}
    async with _serve(_echo_app([])) as client:
        probe = await client.post("/mcp", json=_rpc("server/discover", id=1), headers=headers)
        opened = await client.post("/mcp", json=_initialize(NEWER_VERSION), headers=HEADERS)
    assert probe.status_code == 400
    assert probe.json()["error"]["code"] == -32600
    assert opened.status_code == 200, opened.text
    assert _refusals(caplog) == [
        "mcp_version_probe status=400 reason=protocol_version_unsupported method=server/discover "
        "protocol_version=newer"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(("body", "code", "reason"), [
    (b"", -32700, "body_empty"),
    (b'{"jsonrpc": ', -32700, "json_invalid"),
    (b'{"jsonrpc": "2.0", "method": "\xff"}', -32700, "body_unreadable"),
    (b"[" * 100_000, -32700, "body_unreadable"),
    (b"[]", -32602, "batch_unsupported"),
    (b'"text"', -32602, "envelope_not_object"),
    (b'{"jsonrpc": "1.0", "id": 1, "method": "ping"}', -32602, "jsonrpc_version_invalid"),
    (b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": 5}', -32602, "envelope_invalid"),
])
async def test_a_malformed_body_is_a_400_with_its_reason(body, code, reason, caplog):
    async with _serve(_echo_app([])) as client:
        response = await client.post("/mcp", content=body, headers=HEADERS)
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == code
    assert [line.split()[2] for line in _refusals(caplog)] == [f"reason={reason}"]


@pytest.mark.asyncio
@pytest.mark.parametrize("request_id", [None, True, 1.5, {}])
async def test_a_call_with_an_unusable_id_is_refused_and_never_runs(request_id, caplog):
    calls: list[str] = []
    call = _rpc("tools/call", id=request_id, params={"name": "echo", "arguments": {"text": "x"}})
    async with _serve(_echo_app(calls)) as client:
        response = await client.post("/mcp", json=call, headers=HEADERS)
    assert response.status_code == 400, response.text
    assert calls == []
    assert "reason=request_id_invalid method=tools/call" in _refusals(caplog)[0]


@pytest.mark.asyncio
async def test_a_notification_with_a_null_id_is_still_accepted(caplog):
    async with _serve(_echo_app([])) as client:
        response = await client.post("/mcp", json=_rpc("notifications/initialized", id=None), headers=HEADERS)
    assert response.status_code == 202
    assert _refusals(caplog) == []


@pytest.mark.asyncio
async def test_a_wrong_content_type_is_named(caplog):
    async with _serve(_echo_app([])) as client:
        response = await client.post("/mcp", content=b"{}", headers={**HEADERS, "Content-Type": "text/plain"})
    assert response.status_code == 400
    assert "reason=content_type_invalid" in _refusals(caplog)[0]


@pytest.mark.asyncio
async def test_the_host_check_still_comes_before_the_body():
    async with _serve(_echo_app([])) as client:
        response = await client.post("/mcp", content=b"\xff", headers={**HEADERS, "Host": "other.example"})
    assert response.status_code == 421


@pytest.mark.asyncio
async def test_the_log_line_carries_nothing_from_the_request(caplog):
    headers = {**HEADERS, "MCP-Protocol-Version": MARKER, "Authorization": f"Bearer {MARKER}"}
    message = _rpc(MARKER, id=MARKER, params={MARKER: MARKER})
    async with _serve(_echo_app([])) as client:
        response = await client.post("/mcp", json=message, headers=headers)
    assert response.status_code == 400
    assert _refusals(caplog) == [
        "mcp_protocol_refused status=400 reason=protocol_version_unsupported method=other protocol_version=malformed"
    ]


@pytest.mark.asyncio
async def test_the_knowledge_app_guards_behind_its_bearer_check(client, db, monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger=LOGGER)
    monkeypatch.setattr(mcp_knowledge_protocol, "async_session_factory", session_factory(db))
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    token = await native_token(db, user_id=admin.id, scopes=["knowledge:read"])
    signed_in = {**HEADERS, "Authorization": f"Bearer {token}"}
    probe = json.dumps(_rpc("server/discover", id=1)).encode()
    async with _serve(mcp_knowledge_protocol.create_knowledge_mcp_protocol_app()) as protocol:
        anonymous = await protocol.post("/mcp", content=b"\xff", headers=HEADERS)
        assert anonymous.status_code == 401
        assert _refusals(caplog) == []
        refused = await protocol.post(
            "/mcp", content=probe, headers={**signed_in, "MCP-Protocol-Version": NEWER_VERSION}
        )
        assert refused.status_code == 400
        opened = await protocol.post("/mcp", json=_initialize(NEWER_VERSION), headers=signed_in)
        assert opened.status_code == 200, opened.text
    assert len(_refusals(caplog)) == 1
    assert "method=server/discover protocol_version=newer" in _refusals(caplog)[0]


@pytest.mark.asyncio
async def test_transport_keeps_the_sdk_limit_for_chunked_requests(caplog):
    server = FastMCP("test", stateless_http=True, json_response=True, max_request_body_size=64)

    async def chunks():
        yield b"{" + b" " * 40
        yield b" " * 40 + b"}"

    async with _serve(guarded_transport_app(server)) as client:
        response = await client.post("/mcp", content=chunks(), headers=HEADERS)
    assert response.status_code == 413
    assert not _refusals(caplog)


@pytest.mark.asyncio
async def test_version_exemption_needs_a_request_id(caplog):
    headers = {**HEADERS, "MCP-Protocol-Version": NEWER_VERSION}
    async with _serve(_echo_app([])) as client:
        response = await client.post("/mcp", json=_rpc("initialize"), headers=headers)
    assert response.status_code == 400
    assert "reason=protocol_version_unsupported" in _refusals(caplog)[0]


@pytest.mark.asyncio
async def test_unencodable_request_id_is_refused(caplog):
    async with _serve(_echo_app([])) as client:
        body = json.dumps(_rpc("ping", id=chr(0xD800))).encode()
        response = await client.post("/mcp", content=body, headers=HEADERS)
    assert response.status_code == 400
    assert "reason=request_id_invalid" in _refusals(caplog)[0]
