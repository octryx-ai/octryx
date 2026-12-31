"""The small contracts workflow runs and Work Plans use from the gateway, the devices, the checks and the sessions."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from app.agent.runtime import runtime_fallback
from app.agent.runtime.runtime_chat import chat_with_runtime_fallback
from app.agent.runtime.runtime_fallback import RuntimeFallbackError
from app.models import ToolCall
from app.services.agent_gateway.recorded_calls import call_parameters, in_report_order, runs_command
from app.services.command_analysis.command_parser import redirection_targets, writes_by_redirection
from app.services.devices import device_policy
from app.services.session_workspace import workspace as session_workspace
from app.services.workflow_checks.test_command_outcome import reports_tests


@pytest.mark.parametrize(("command", "targets", "writes"), [
    ("echo x > a.txt 2>> b.log", ["a.txt", "b.log"], True),
    ("pytest 2>&1 >&2", [], False),
    ("cat <<'EOF' > out\nx > not-a-target\nEOF", ["out"], True),
    ("echo x >", [], True),  # it would write, but names no file
    ("cat < in", [], False),
    ("echo 'open", None, None),
])
def test_redirections_name_their_files_and_an_unparsable_command_is_explicit(command, targets, writes):
    assert (redirection_targets(command), writes_by_redirection(command)) == (targets, writes)


def _call(at: datetime | None, block: object, command: str = "pytest -q") -> ToolCall:
    return ToolCall(tool_name="Bash", created_at=at, parameters={"block_index": block, "command": command,
                                                                 "input": {"command": command}})


def test_recorded_calls_are_ordered_by_time_then_block_and_matched_by_command():
    early, late = datetime(2026, 1, 1), datetime(2026, 1, 2)
    rows = [_call(late, 1), _call(late, 0), _call(early, 9), _call(None, "x")]
    assert in_report_order(iter(rows)) == [rows[3], rows[2], rows[1], rows[0]]
    assert runs_command(rows[0], [("npm", "test"), ("pytest",)])
    assert not runs_command(rows[0], [("npm", "test")]) and not runs_command(rows[0], [])
    assert not runs_command(ToolCall(tool_name="Read", parameters={"command": "pytest"}), [("pytest",)])
    assert call_parameters(ToolCall(tool_name="Bash", parameters=None)) == {}


@pytest.mark.parametrize(("text", "reported"), [
    ("3 passed in 0.1s", True), ("ERROR collecting tests/test_x.py", True), ("sh: pytest: command not found", False),
    ("", False)])
def test_output_reports_tests_when_the_runner_itself_started(text, reported):
    assert reports_tests(text) is reported


@pytest.mark.asyncio
@pytest.mark.parametrize(("engine", "codex"), [("codex", True), ("claude_code", False)])
async def test_the_seat_rule_is_asked_for_the_engine_the_person_uses(monkeypatch, engine, codex):
    asked = []

    async def effective(_db, *, user_id, workspace_id):
        assert (user_id, workspace_id) == ("u1", "w1")
        return SimpleNamespace(engine=engine)

    async def decide(_db, workspace_id, **kwargs):
        asked.append((workspace_id, kwargs))
        return "decision"

    monkeypatch.setattr("app.services.agent_gateway.engine_policy.effective_engine", effective)
    monkeypatch.setattr("app.services.agent_gateway.seat_policy.workspace_seat_decision", decide)
    assert await device_policy.person_seat_decision(None, user_id="u1", workspace_id="w1", principal="p") == "decision"
    assert asked == [("w1", {"codex": codex, "principal": "p"})]


@pytest.mark.asyncio
async def test_a_sessions_default_folder_stays_inside_the_base_folder(monkeypatch, tmp_path):
    async def configured(_db, _key):
        return str(tmp_path)

    monkeypatch.setattr(session_workspace, "get_system_config_value", configured)
    base = tmp_path.resolve()
    assert await session_workspace.default_session_workspace_root(None, "s-1") == base / "s-1"
    escaping = await session_workspace.default_session_workspace_root(None, "../../etc")
    assert escaping.parent == base


class _Client:
    def __init__(self, content: str, seen: list) -> None:
        self.content, self.seen = content, seen

    async def chat(self, **kwargs):
        self.seen.append(kwargs)
        if not self.content:
            raise ConnectionError("synthetic outage")
        return {"content": self.content}

    async def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_the_runtime_chat_falls_back_once_through_the_runtimes_and_reports_its_attempts(monkeypatch):
    seen: list[dict] = []
    contents = {"down": "", "up": "a plan"}
    monkeypatch.setattr(runtime_fallback, "_default_get_provider",
                        lambda **runtime: _Client(contents[runtime["provider_name"]], seen))
    request = {"messages": [{"role": "user", "content": "plan"}], "tools": None, "max_tokens": 50,
               "reasoning_effort": "low", "request_timeout_seconds": 5.0}
    down, up = ({"provider_name": name, "model": name, "driver": "litellm", "max_runtime_retries": 0}
                for name in ("down", "up"))
    response, runtime, attempts = await chat_with_runtime_fallback([down, up], **request)
    assert (response["content"], runtime["model"]) == ("a plan", "up")
    assert [attempt["status"] for attempt in attempts] == ["error", "success"]
    assert (seen[-1]["max_tokens"], seen[-1]["reasoning_effort"], seen[-1]["tools"]) == (50, "low", None)
    with pytest.raises(RuntimeFallbackError) as failed:
        await chat_with_runtime_fallback([down], **request)
    assert [attempt["status"] for attempt in failed.value.runtime_attempts] == ["error"]
