from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

acp = pytest.importorskip("acp")
from acp.schema import AllowedOutcome, RequestPermissionResponse, TextContentBlock  # noqa: E402

from octryx_claude.acp_updates import ALLOW_ONCE  # noqa: E402
from octryx_claude.state import LocalState  # noqa: E402

from .acp_fake_agent import STATE_ENV  # noqa: E402
from .acp_support import SESSION_KEY, TOOL_USE_ID, sign_in  # noqa: E402

CLIENT_ROOT = Path(__file__).resolve().parents[1]


class EditorClient:
    def __init__(self) -> None:
        self.updates: list = []
        self.asked: list = []

    async def request_permission(self, session_id, tool_call, options, **kwargs):
        self.asked.append((session_id, tool_call, options))
        return RequestPermissionResponse(outcome=AllowedOutcome(option_id=options[0].option_id))

    async def session_update(self, session_id, update, **kwargs):
        self.updates.append(update)


@pytest.mark.asyncio
async def test_the_official_acp_client_drives_a_turn_with_a_permission_request(tmp_path):
    editor = EditorClient()
    async with acp.spawn_agent_process(editor, sys.executable, "-m", "tests.acp_fake_agent",
                                       cwd=CLIENT_ROOT) as (connection, _process):
        initialized = await connection.initialize(protocol_version=acp.PROTOCOL_VERSION)
        created = await connection.new_session(cwd=str(tmp_path), mcp_servers=[])
        answer = await connection.prompt(session_id=created.session_id,
                                         prompt=[TextContentBlock(text="Run the tests")])

    assert initialized.protocol_version == 1 and initialized.agent_capabilities.load_session is False
    assert created.session_id == SESSION_KEY and answer.stop_reason == "end_turn"
    (session_id, tool_call, options), = editor.asked
    assert session_id == SESSION_KEY and tool_call.tool_call_id == TOOL_USE_ID
    assert options[0].option_id == ALLOW_ONCE and options[0].kind == "allow_once"
    kinds = [update.session_update for update in editor.updates]
    assert kinds[0] == "agent_message_chunk" and kinds[-1] == "tool_call_update"
    assert editor.updates[-1].status == "completed"


@pytest.mark.asyncio
async def test_the_official_acp_client_loads_a_session_a_former_agent_process_made(tmp_path):
    state = LocalState(tmp_path / "state").ensure()
    sign_in(state, "user-1")
    env = {**os.environ, STATE_ENV: str(state.root)}
    async with acp.spawn_agent_process(EditorClient(), sys.executable, "-m", "tests.acp_fake_agent", env=env,
                                       cwd=CLIENT_ROOT) as (connection, _process):
        initialized = await connection.initialize(protocol_version=acp.PROTOCOL_VERSION)
        created = await connection.new_session(cwd=str(tmp_path), mcp_servers=[])
        await connection.prompt(session_id=created.session_id, prompt=[TextContentBlock(text="Run the tests")])
    editor = EditorClient()
    async with acp.spawn_agent_process(editor, sys.executable, "-m", "tests.acp_fake_agent", env=env,
                                       cwd=CLIENT_ROOT) as (connection, _process):
        await connection.initialize(protocol_version=acp.PROTOCOL_VERSION)
        loaded = await connection.load_session(cwd=str(tmp_path), session_id=created.session_id, mcp_servers=[])

    assert initialized.agent_capabilities.load_session is True and loaded is not None
    kinds = [update.session_update for update in editor.updates]
    assert kinds == ["user_message_chunk", "agent_message_chunk", "tool_call"]
    assert editor.updates[0].content.text == "Run the tests" and editor.updates[2].status == "completed"
