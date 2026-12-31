import json
import subprocess
import sys
import tomllib

import pytest

from octryx_claude import codex_cli, codex_config, codex_driver, codex_hook_guard, plain_driver
from octryx_claude.device_sdk import DriverStartError
from tests.codex_appserver_fake import fake_appserver
from tests.codex_driver_support import codex_prepared, stop_replay
from tests.test_codex_driver_turns import ANSWER, _requests, _run, _work


def test_terminal_requires_the_platform_before_start(tmp_path):
    prepared = codex_prepared(tmp_path)
    home = codex_config.prepare_home(prepared, sandboxed=True, interactive=True)
    server = tomllib.loads((home / "config.toml").read_text())["mcp_servers"]["octryx_knowledge"]
    assert server["required"] is True
    assert server["startup_timeout_sec"] == codex_driver.codex_readiness.MCP_STARTUP_SECONDS


def test_knowledge_only_exec_has_no_shell_or_agents(tmp_path):
    prepared = codex_prepared(tmp_path)
    prepared.extra.update(knowledge_only=True, permission_mode="plan")
    home = codex_config.prepare_home(prepared, sandboxed=True, interactive=True)
    config = tomllib.loads((home / "config.toml").read_text())
    assert config["features"]["shell_tool"] is False
    assert config["agents"]["enabled"] is False
    assert config["sandbox_mode"] == "read-only"
    assert "--knowledge-only" in config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    tools = config["mcp_servers"]["octryx_knowledge"]["enabled_tools"]
    assert "tool_call" in tools and "workflow_confirm" not in tools


@pytest.mark.parametrize(("tool", "args", "allowed"), [
    ("Bash", {"command": "mcp call"}, False), ("apply_patch", {}, False),
    ("mcp__other__knowledge_read", {}, False), ("mcp__octryx_knowledge__workflow_confirm", {}, False),
    ("mcp__octryx_knowledge__tool_call", {"name": "workflow_confirm"}, False),
    ("mcp__octryx_knowledge__tool_call", {"name": "tool_call"}, False),
    ("mcp__octryx_knowledge__tool_call", {"name": "work_item_context"}, True),
    ("mcp__octryx_knowledge__knowledge_search", {}, True),
])
def test_guard_allows_only_knowledge_reads(tool, args, allowed):
    reply = json.dumps({"hookSpecificOutput": {"permissionDecision": "allow"}})
    cmd = [sys.executable, "-I", codex_hook_guard.__file__, "3", sys.executable, "-c",
           f"print({reply!r})", "--knowledge-only"]
    done = subprocess.run(cmd, input=json.dumps({"tool_name": tool, "tool_input": args}),
                          text=True, capture_output=True, check=False)
    assert done.returncode == (0 if allowed else 2)


@pytest.mark.parametrize("flags", [[], ["exec", "--enable", "shell_tool", "query"],
                                   ["exec", "--cd", "/tmp", "query"], ["resume", "query"]])
def test_knowledge_only_rejects_uncontrolled_commands(launch_env, flags):
    assert codex_cli.run(["--knowledge-only", "--", *flags], launch_env["state"]) == 2
    assert "/sessions/register" not in launch_env["steps"]


def test_device_refuses_stale_tools_when_discovery_failed(tmp_path):
    codex = fake_appserver(tmp_path / "bin", stale_tools=True, turns=[ANSWER])
    with pytest.raises(DriverStartError, match="codex_platform_tools_unavailable"):
        _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert not _requests(tmp_path / "bin", "turn/start")


def test_device_waits_for_delayed_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay((None, True)))
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)
    codex = fake_appserver(tmp_path / "bin", pending_checks=2, turns=[ANSWER])
    _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert len(_requests(tmp_path / "bin", "mcpServerStatus/list")) == 4
    assert len(_requests(tmp_path / "bin", "turn/start")) == 1


def test_device_timeout_starts_no_turn(tmp_path, monkeypatch):
    monkeypatch.setattr(codex_driver, "MCP_READY_SECONDS", 0.2)
    codex = fake_appserver(tmp_path / "bin", pending_checks=100, turns=[ANSWER])
    with pytest.raises(DriverStartError, match="codex_platform_tools_unavailable"):
        _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert not _requests(tmp_path / "bin", "turn/start")


@pytest.mark.parametrize(("tools", "ready"), [
    ([], False), (["workflow_confirm"], False), (["tool_search"], False),
    (["tool_call"], False), (["tool_search", "tool_call"], True), (["knowledge_search"], True),
])
def test_knowledge_readiness_requires_usable_tools(monkeypatch, tools, ready):
    import httpx

    from octryx_claude import codex_mcp
    from octryx_claude.platform import SessionContext

    def respond(request):
        assert request.headers["Authorization"] == "Bearer local"
        assert json.loads(request.content)["method"] == "tools/list"
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1,
                                        "result": {"tools": [{"name": name} for name in tools]}})

    monkeypatch.setattr(codex_mcp, "get_access_token", lambda *_args, **_kwargs: "local")
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        error = codex_mcp.knowledge_refusal(None, SessionContext("https://example.test", "s", "w"), http)
    assert error == ("" if ready else "no_read_tools")


@pytest.mark.parametrize("guard_ok", [True, False])
def test_no_codex_process_without_guard_and_usable_inventory(launch_env, monkeypatch, tmp_path, guard_ok, capsys):
    from octryx_claude import codex_mcp, codex_trust, supervisor
    from tests.codex_driver_support import codex_launch

    codex_launch(monkeypatch, tmp_path, launch_env=launch_env)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(codex_trust, "guard_runs", lambda _: guard_ok)
    monkeypatch.setattr(codex_mcp, "knowledge_refusal", lambda *_: "no_read_tools")
    monkeypatch.setattr(supervisor, "supervise", lambda *_: pytest.fail("unexpected Codex process"))
    assert codex_cli.run(["--knowledge-only", "--", "exec", "--json", "query"], launch_env["state"]) == 2
    assert ("no_read_tools" if guard_ok else "codex_hook_guard_unavailable") in capsys.readouterr().err


def test_versioned_http_error_reports_status_only(tmp_path):
    codex = fake_appserver(tmp_path / "bin", tools=False, tools_error="HTTP/1.1 403 Forbidden")
    events = []
    with pytest.raises(DriverStartError, match="codex_platform_tools_unavailable"):
        _run(codex, codex_prepared(tmp_path), _work(tmp_path), events=events)
    assert {"kind": "error", "message": "codex_platform_tools_unavailable: http_403"} in events


@pytest.mark.parametrize("interactive", [False, True])
def test_handshake_budget_covers_token_broker_and_leaves_time_for_status(tmp_path, interactive):
    from octryx_claude import token_broker

    home = codex_config.prepare_home(codex_prepared(tmp_path), sandboxed=True, interactive=interactive,
                                     device_turn=not interactive)
    server = tomllib.loads((home / "config.toml").read_text())["mcp_servers"]["octryx_knowledge"]
    assert token_broker.TIMEOUT_SECONDS < server["startup_timeout_sec"] < codex_driver.MCP_READY_SECONDS
    assert bool(server.get("required")) == interactive


@pytest.mark.asyncio
async def test_stop_during_pending_inventory_cancels_single_request():
    import asyncio

    from octryx_claude import codex_readiness

    calls = []
    cancelled = asyncio.Event()

    class Client:
        async def request(self, method, params, timeout):
            calls.append(method)
            try:
                await asyncio.sleep(2)
                return {}
            finally:
                cancelled.set()

    def stop():
        if calls:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        await asyncio.wait_for(codex_readiness.thread_refusal(
            Client(), thread="t", servers=set(), origin="https://example.test", check_stop=stop,
            timeout=5, poll=0.01), 0.5)
    assert calls == ["mcpServerStatus/list"] and cancelled.is_set()


def test_local_helpers_use_the_declared_interpreter_and_preserve_argv(tmp_path):
    import shlex

    prepared = codex_prepared(tmp_path / "project with a 'quote'")
    prepared.extra.update(knowledge_only=True, permission_mode="plan")
    home = codex_config.prepare_home(prepared, sandboxed=True, interactive=True)
    wrapper = str(home / codex_config.ENV_WRAPPER)
    config = tomllib.loads((home / "config.toml").read_text())
    auth = config["model_providers"]["octryx"]["auth"]
    assert [auth["command"], *auth["args"]] == ["/bin/sh", wrapper, "api-key-helper"]
    header = config["mcp_servers"]["octryx_knowledge"]["http_headers_helper"]
    assert shlex.split(header) == ["/bin/sh", wrapper, "mcp-headers"]
    for event in ("PreToolUse", "PostToolUse", "Stop"):
        command = shlex.split(config["hooks"][event][0]["hooks"][0]["command"])
        assert command[command.index(wrapper) - 1] == "/bin/sh"


def test_other_tools_do_not_satisfy_a_phase_read(tmp_path):
    prepared = codex_prepared(tmp_path)
    prepared.extra["phase_knowledge"] = ("knowledge_read",)
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    with pytest.raises(DriverStartError, match="codex_platform_tools_unavailable"):
        _run(codex, prepared, _work(tmp_path))
    assert not _requests(tmp_path / "bin", "turn/start")
