from __future__ import annotations

import pytest

from octryx_claude import acp_server
from octryx_claude.acp_wire import PARSE_ERROR

from .acp_support import Client, agent


@pytest.mark.asyncio
async def test_an_oversized_or_too_deep_frame_is_a_parse_error_and_the_agent_keeps_serving(monkeypatch):
    monkeypatch.setattr(acp_server, "MAX_LINE_BYTES", 256 * 1024)
    client = Client()
    served, _opener = agent()
    await client.start(served)

    await client.raw(b'{"jsonrpc": "2.0", "method": "x", "params": {"p": "' + b"a" * 512 * 1024 + b'"}}')
    await client.raw(b"[" * 100_000 + b"]" * 100_000)
    initialized = await client.request("initialize", {"protocolVersion": 1})

    assert initialized["result"]["protocolVersion"] == 1
    assert len(client.unanswerable) >= 2
    assert {message["error"]["code"] for message in client.unanswerable} == {PARSE_ERROR}
    await client.stop()
