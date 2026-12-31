from __future__ import annotations

import asyncio

import pytest

from octryx_claude import acp_session, cli_parsers, codex_driver, codex_trust, engine_choice, plain_driver
from octryx_claude.acp_updates import REJECT_ONCE
from octryx_claude.codex_driver import CodexDriver
from octryx_claude.platform import PlatformResult
from tests.acp_support import SESSION_KEY, Client, Opener, agent
from tests.codex_appserver_fake import calls, fake_appserver
from tests.codex_driver_support import codex_launch, codex_prepared, stop_replay

PROMPT = [{"type": "text", "text": "Run the tests"}]
TURN = [
    {"request": "item/commandExecution/requestApproval", "params": {"itemId": "c1", "command": "make test"}},
    {"notify": "item/started", "params": {"item": {"id": "c1", "type": "commandExecution", "command": "make test"}}},
    {"notify": "item/completed", "params": {"item": {"id": "c1", "type": "commandExecution", "status": "completed",
                                                     "exitCode": 0, "aggregatedOutput": "2 passed"}}},
    {"notify": "item/agentMessage/delta", "params": {"itemId": "a", "delta": "Tests pass."}},
    {"notify": "item/completed", "params": {"item": {"id": "a", "type": "agentMessage", "text": "Tests pass."}}},
    {"status": "completed"},
]


@pytest.fixture(autouse=True)
def _judged_stop(monkeypatch):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay((None, True)))
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)


async def _codex_client(tmp_path, client: Client, turns):
    codex = fake_appserver(tmp_path / "bin", turns=turns)
    opener = Opener(new_driver=lambda: CodexDriver(str(codex)), prepared=codex_prepared(tmp_path), whole_texts=True)
    served, _opener = agent(opener)
    await client.start(served)
    work = tmp_path / "work"
    work.mkdir()
    await client.request("session/new", {"cwd": str(work), "mcpServers": []})
    return codex


def _notice(text: str) -> dict:
    return {"notify": "item/completed", "params": {"item": {"id": "a", "type": "agentMessage", "text": text}}}


def _texts(client: Client) -> list[str]:
    return [update["update"]["content"]["text"] for update in client.updates
            if update["update"]["sessionUpdate"] == "agent_message_chunk"]


@pytest.mark.asyncio
async def test_a_codex_turn_asks_the_editor_for_the_command_codex_asks_for(tmp_path):
    client = Client()
    codex = await _codex_client(tmp_path, client, [TURN, TURN])

    first = await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})
    second = await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    assert first["result"] == second["result"] == {"stopReason": "end_turn"}
    asked = client.permission_requests[0]["toolCall"]
    assert asked["toolCallId"] == "c1" and asked["kind"] == "execute" and asked["rawInput"]["command"] == "make test"
    done = [update["update"] for update in client.updates if update["update"].get("status") == "completed"]
    assert done[0]["toolCallId"] == "c1" and done[0]["content"][0]["content"]["text"] == "2 passed"
    assert _texts(client) == ["Tests pass.", "Tests pass."]  # streamed once per turn, never repeated whole
    decisions = [call["result"] for call in calls(codex.parent) if "decision" in call.get("result", {})]
    assert decisions == [{"decision": "accept"}, {"decision": "accept"}]
    assert [call["params"]["threadId"] for call in calls(codex.parent) if call.get("method") == "thread/resume"] \
        == ["th-1"]
    await client.stop()


@pytest.mark.asyncio
async def test_a_command_rejected_in_the_editor_is_declined_to_codex(tmp_path):
    client = Client({"outcome": {"outcome": "selected", "optionId": REJECT_ONCE}})
    codex = await _codex_client(tmp_path, client, [TURN])

    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    decisions = [call["result"] for call in calls(codex.parent) if "decision" in call.get("result", {})]
    assert decisions == [{"decision": "decline"}]
    await client.stop()


@pytest.mark.asyncio
async def test_a_launcher_notice_without_a_stream_reaches_the_editor(tmp_path):
    client = Client()
    await _codex_client(tmp_path, client, [[_notice("Done."), {"status": "completed"}]])

    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    assert _texts(client) == ["Done.\n"]
    await client.stop()


def test_a_codex_editor_session_opens_like_octryx_codex(launch_env, tmp_path, monkeypatch):
    codex_launch(monkeypatch, tmp_path, launch_env=launch_env, turns=[[_notice("Done."), {"status": "completed"}]])
    monkeypatch.chdir(tmp_path)
    args = cli_parsers.subcommand_parser().parse_args(["acp", "--engine", "codex"])

    session = acp_session.open_codex_session(args, launch_env["state"], str(tmp_path))

    try:
        assert launch_env["bodies"]["/sessions/register"]["engine"] == engine_choice.CODEX
        assert "/sessions/hook-key" in launch_env["steps"]
        assert session.prepared.profile == "governed" and session.prepared.extra["gateway"]["session_key"] == \
            session.session_id
        work = tmp_path / "work"
        work.mkdir()
        # The test's launcher state lies in the temp folder, which Codex's sandbox may write; an installed launcher
        # keeps it in the home folder.
        monkeypatch.setattr(codex_trust, "sandbox_roots", lambda _sandbox, cwd: [cwd])

        async def emit(_event):
            pass

        result = asyncio.run(session.new_driver().run_turn(session.prepared, cwd=str(work), prompt="Build it",
                                                           resume=None, emit=emit))
        assert result["status"] == "success"
    finally:
        session.close()


def test_a_refused_hook_key_is_the_editors_error_for_codex(launch_env, tmp_path, monkeypatch):
    codex_launch(monkeypatch, tmp_path, launch_env=launch_env)
    monkeypatch.chdir(tmp_path)
    launch_env["hook_key"] = PlatformResult("refused", body={}, status_code=409, state="denied",
                                            reason="already_registered")
    args = cli_parsers.subcommand_parser().parse_args(["acp", "--engine", "codex"])

    with pytest.raises(acp_session.SessionRefusedError) as refused:
        acp_session.open_codex_session(args, launch_env["state"], str(tmp_path))

    assert str(refused.value) == "session not started: hook key denied/already_registered"


@pytest.mark.asyncio
async def test_a_cancelled_turns_stream_does_not_hide_the_next_turns_notice(tmp_path):
    client = Client()
    await _codex_client(tmp_path, client, [[_notice("Done."), {"status": "completed"}]])
    client.agent._sessions[SESSION_KEY].view.streamed = True

    await client.request("session/prompt", {"sessionId": SESSION_KEY, "prompt": PROMPT})

    assert _texts(client) == ["Done.\n"]
    await client.stop()


def test_codex_refused_by_the_workspace_is_the_editors_error(launch_env, tmp_path, monkeypatch):
    monkeypatch.setattr(engine_choice, "fetch", lambda *_a, **_k: engine_choice.EngineSetting(
        engine=engine_choice.CLAUDE_CODE, source="workspace", allowed=(engine_choice.CLAUDE_CODE,), known=True))
    monkeypatch.chdir(tmp_path)
    args = cli_parsers.subcommand_parser().parse_args(["acp", "--engine", "codex"])

    with pytest.raises(acp_session.SessionRefusedError) as refused:
        acp_session.open_codex_session(args, launch_env["state"], str(tmp_path))

    assert "engine_not_allowed_in_workspace" in str(refused.value)
    assert "/sessions/register" not in launch_env["steps"]
