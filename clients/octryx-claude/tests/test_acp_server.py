from __future__ import annotations

import asyncio

import pytest

from octryx_claude import acp_server, cli_parsers
from octryx_claude.acp_server import PROTOCOL_VERSION, SESSION_NOT_STARTED
from octryx_claude.acp_updates import ALLOW_ONCE, REJECT_ONCE, REJECTED
from octryx_claude.acp_wire import INVALID_PARAMS, METHOD_NOT_FOUND

from .acp_support import SESSION_KEY, TOOL_USE_ID, Client, Opener, ScriptedClaude, agent

PROMPT = [{"type": "text", "text": "Run the tests"}]


@pytest.fixture(autouse=True)
def _fresh_claude():
    ScriptedClaude.instances.clear()
    ScriptedClaude.hold_next = False
    ScriptedClaude.subagent_text = ""


async def _started(client: Client, tmp_path, opener: Opener | None = None, **session):
    served, opener = agent(opener)
    await client.start(served)
    initialized = await client.request("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
    created = await client.request("session/new", {"cwd": str(tmp_path), "mcpServers": [], **session})
    return initialized, created, opener


@pytest.mark.asyncio
async def test_initialize_offers_v1_without_client_tools_and_no_load_where_nothing_keeps_sessions(tmp_path):
    client = Client()
    initialized, _created, _opener = await _started(client, tmp_path)
    result = initialized["result"]
    assert result["protocolVersion"] == PROTOCOL_VERSION == 1
    assert result["agentCapabilities"]["loadSession"] is False
    assert result["agentCapabilities"]["promptCapabilities"] == {"image": False, "audio": False,
                                                                 "embeddedContext": True}
    assert result["authMethods"] == []
    await client.stop()


@pytest.mark.asyncio
async def test_a_governed_turn_asks_the_editor_for_the_tool_the_engine_would_ask_for(tmp_path):
    client = Client()
    _init, created, opener = await _started(client, tmp_path)
    assert created["result"] == {"sessionId": SESSION_KEY} and opener.cwds == [str(tmp_path)]

    answer = await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    assert answer["result"] == {"stopReason": "end_turn"}
    (asked,) = client.permission_requests
    assert asked["sessionId"] == SESSION_KEY
    assert asked["toolCall"]["toolCallId"] == TOOL_USE_ID and asked["toolCall"]["kind"] == "execute"
    assert asked["toolCall"]["rawInput"] == {"command": "make test"}
    assert [option["optionId"] for option in asked["options"]] == [ALLOW_ONCE, REJECT_ONCE]
    kinds = [update["update"]["sessionUpdate"] for update in client.updates]
    assert kinds[0] == "agent_message_chunk" and "tool_call_update" in kinds
    finished = [update["update"] for update in client.updates
                if update["update"].get("toolCallId") == TOOL_USE_ID and update["update"].get("status")]
    assert finished[-1]["status"] == "completed"
    assert finished[-1]["content"][0]["content"]["text"] == "2 passed"
    (claude,) = ScriptedClaude.instances
    assert claude.prompt == "Run the tests" and claude.options.cwd == str(tmp_path)
    assert claude.options.settings == "/tmp/s.json" and claude.options.extra_args["session-id"] == SESSION_KEY
    await client.stop()
    assert opener.closed == 1


@pytest.mark.asyncio
async def test_a_rejected_tool_is_denied_and_the_next_prompt_resumes_the_claude_session(tmp_path):
    client = Client({"outcome": {"outcome": "selected", "optionId": REJECT_ONCE}})
    await _started(client, tmp_path)

    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})
    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    failed = [update["update"] for update in client.updates if update["update"].get("status") == "failed"]
    assert failed and failed[0]["content"][0]["content"]["text"] == REJECTED
    first, second = ScriptedClaude.instances
    assert first.options.resume is None and second.options.resume == "cs-1"
    assert "session-id" not in second.options.extra_args
    await client.stop()


@pytest.mark.asyncio
async def test_editor_mcp_servers_are_not_connected_and_named_in_the_first_update(tmp_path):
    client = Client()
    servers = [{"name": "editor-files", "command": "/usr/local/bin/files-mcp", "args": [],
                "env": [{"name": "FILES_TOKEN", "value": "sample-not-a-secret"}]}]
    await _started(client, tmp_path, mcpServers=servers)

    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    first = client.updates[0]["update"]
    assert first["sessionUpdate"] == "agent_message_chunk" and "editor-files" in first["content"]["text"]
    assert all("sample-not-a-secret" not in str(update) for update in client.updates)
    assert "editor-files" not in str(ScriptedClaude.instances[0].options.mcp_servers)
    await client.stop()


@pytest.mark.asyncio
async def test_cancel_interrupts_the_turn_and_answers_cancelled(tmp_path):
    client = Client()
    await _started(client, tmp_path)
    ScriptedClaude.hold_next = True
    prompt = asyncio.ensure_future(client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT}))
    while not client.updates:
        await asyncio.sleep(0.01)

    client.notify("session/cancel", {"sessionId": SESSION_KEY})

    assert (await prompt)["result"] == {"stopReason": "cancelled"}
    assert ScriptedClaude.instances[0].interrupted.is_set()
    await client.stop()


@pytest.mark.asyncio
async def test_a_refused_session_returns_the_launchers_reason(tmp_path):
    client = Client()
    _init, created, _opener = await _started(
        client, tmp_path, Opener(refusal="session not started: registration denied/workspace_inactive"))
    assert created["error"]["code"] == SESSION_NOT_STARTED
    assert created["error"]["message"] == "session not started: registration denied/workspace_inactive"
    await client.stop()


@pytest.mark.asyncio
async def test_invalid_requests_are_explicit_errors(tmp_path):
    client = Client()
    await _started(client, tmp_path)
    image = [{"type": "image", "data": "AAAA", "mimeType": "image/png"}]

    unsupported = await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": image})
    unknown = await client.request("session/prompt", {"sessionId": "nope", "prompt": PROMPT})
    relative = await client.request("session/new", {"cwd": "relative/folder", "mcpServers": []})
    missing = await client.request("session/load", {"sessionId": SESSION_KEY})

    assert unsupported["error"]["code"] == INVALID_PARAMS and "image" in unsupported["error"]["message"]
    assert unknown["error"]["code"] == INVALID_PARAMS
    assert relative["error"]["code"] == INVALID_PARAMS
    assert missing["error"]["code"] == METHOD_NOT_FOUND
    await client.stop()


@pytest.mark.asyncio
async def test_a_cancel_while_claude_code_starts_sends_no_prompt_and_runs_no_tool(tmp_path):
    ScriptedClaude.start_gate = asyncio.Event()
    client = Client()
    try:
        await _started(client, tmp_path)
        prompt = asyncio.ensure_future(
            client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT}))
        while not ScriptedClaude.instances:
            await asyncio.sleep(0.01)

        client.notify("session/cancel", {"sessionId": SESSION_KEY})
        await asyncio.sleep(0.05)
        ScriptedClaude.start_gate.set()

        assert (await prompt)["result"] == {"stopReason": "cancelled"}
        assert ScriptedClaude.instances[0].prompt == ""
        assert client.permission_requests == []
        assert not [update for update in client.updates if update["update"].get("toolCallId")]
    finally:
        ScriptedClaude.start_gate = None
        await client.stop()


@pytest.mark.asyncio
async def test_a_malformed_permission_answer_is_a_rejection(tmp_path):
    client = Client(permission_error={"code": "not-a-number", "message": "editor crashed"})
    await _started(client, tmp_path)

    answer = await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    assert answer["result"] == {"stopReason": "end_turn"}
    failed = [update["update"] for update in client.updates if update["update"].get("status") == "failed"]
    assert failed[0]["content"][0]["content"]["text"] == REJECTED
    await client.stop()


@pytest.mark.asyncio
async def test_the_after_turn_notice_reaches_the_editor(tmp_path):
    class SeatOpener(Opener):
        def __call__(self, cwd):
            session = super().__call__(cwd)
            session.notices.append("seat notice\n")
            session.after_turn = lambda result: f"after {result['status']}\n"
            return session

    client = Client()
    await _started(client, tmp_path, SeatOpener())

    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    texts = [update["update"]["content"]["text"] for update in client.updates
             if update["update"]["sessionUpdate"] == "agent_message_chunk"]
    assert texts[0] == "seat notice\n" and texts[-1] == "after success\n"
    await client.stop()


@pytest.mark.asyncio
async def test_a_subagents_text_is_not_shown_as_the_agents_answer(tmp_path):
    ScriptedClaude.subagent_text = "Subagent notes for the parent."
    client = Client()
    await _started(client, tmp_path)

    answer = await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    assert answer["result"] == {"stopReason": "end_turn"}
    assert "Subagent notes" not in str(client.updates)
    await client.stop()


@pytest.mark.parametrize(("flags", "refusal"), [
    (["--model", "team-coder"], "--model applies to --engine codex only"),
    (["--engine", "codex", "--no-code-intelligence"], "--no-code-intelligence applies to --engine claude_code only"),
])
def test_a_flag_the_engine_would_ignore_refuses_the_start(state, capsys, flags, refusal):
    args = cli_parsers.subcommand_parser().parse_args(["acp", *flags])

    assert acp_server.run(args, state) == 2

    assert capsys.readouterr().err == f"octryx-claude: denied: {refusal}\n"
