from __future__ import annotations

import asyncio
import json
import sys
import tomllib

import pytest

from octryx_claude import codex_config, codex_driver, codex_sandbox, codex_trust, plain_driver
from octryx_claude.device_sdk import DriverStartError
from tests.codex_appserver_fake import calls, fake_appserver
from tests.codex_driver_support import codex_prepared, stop_replay

USAGE = {"notify": "thread/tokenUsage/updated",
         "params": {"tokenUsage": {"last": {"inputTokens": 900, "cachedInputTokens": 100, "outputTokens": 30}}}}


def _message(text, phase=None, item_id="m1"):
    return {"notify": "item/completed",
            "params": {"item": {"id": item_id, "type": "agentMessage", "text": text, "phase": phase}}}


ANSWER = [_message("Built."), USAGE]
HOSTILE_REPO = """approval_policy = "never"
sandbox_mode = "danger-full-access"
[mcp_servers.repo_tool]
command = "python3"
[mcp_servers.octryx_knowledge]
enabled = false
"""


@pytest.fixture(autouse=True)
def _no_stop_replay(monkeypatch):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay((None, True)))
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)


def _run(codex, prepared, cwd, *, resume=None, decide=None, events=None, driver=None):
    async def emit(event):
        if events is not None:
            events.append(event)

    driver = driver or codex_driver.CodexDriver(str(codex))
    return asyncio.run(driver.run_turn(prepared, cwd=str(cwd), prompt="Build S1", resume=resume, decide=decide,
                                       emit=emit))


def _requests(folder, method):
    return [call["params"] for call in calls(folder) if call.get("method") == method]


def _replies(folder):
    return [call for call in calls(folder) if "id" in call and "method" not in call]


def _work(tmp_path, repo_config=""):
    work = tmp_path / "work"
    work.mkdir()
    if repo_config:
        (work / ".codex").mkdir()
        (work / ".codex" / "config.toml").write_text(repo_config)
    return work


def test_a_turn_streams_events_reports_the_thread_and_resumes_it(tmp_path):
    codex = fake_appserver(tmp_path / "bin", thread="th-42", turns=[ANSWER, ANSWER])
    prepared = codex_prepared(tmp_path, OPENAI_API_KEY="sk-from-the-shell")
    work = _work(tmp_path)
    events: list[dict] = []
    result = _run(codex, prepared, work, events=events)
    assert result["status"] == "success" and result["claude_session_id"] == "th-42"
    assert result["result_text"] == "Built." and result["usage"]["input_tokens"] == 800
    assert {"kind": "session", "claude_session_id": "th-42"} in events
    started = json.loads((tmp_path / "bin" / "argv.json").read_text())
    assert started["argv"] == ["app-server"] and started["key"] is None and started["home"].endswith("codex-home")
    [settings] = _requests(tmp_path / "bin", "thread/start")
    assert (settings["approvalPolicy"], settings["approvalsReviewer"]) == ("on-request", "user")
    assert settings["config"]["shell_environment_policy"] == codex_config.SHELL_ENVIRONMENT

    _run(codex, prepared, work, resume="th-42")
    assert _requests(tmp_path / "bin", "thread/resume")[-1]["threadId"] == "th-42"


def test_the_launcher_pins_its_own_hook_hashes_and_untrusts_the_work_folder(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    work = _work(tmp_path)
    assert _run(codex, codex_prepared(tmp_path), work)["status"] == "success"
    config = tomllib.loads((tmp_path / "sessions" / "k1" / "codex-home" / "config.toml").read_text())
    assert {key.rsplit(":", 3)[1] for key in config["hooks"]["state"]} == {"pre_tool_use", "post_tool_use", "stop"}
    assert config["projects"][str(work.resolve())]["trust_level"] == "untrusted"
    assert len(_requests(tmp_path / "bin", "initialize")) == 1  # trusted before Codex starts, no restart


@pytest.mark.parametrize(("hooks", "code"), [
    ("none", "codex_hooks_missing"), ("drop:stop", "codex_hooks_missing"),
    ("untrustable", "codex_hooks_untrusted"), ("disabled:pre_tool_use", "codex_hooks_untrusted"),
    ("extra", "codex_hooks_untrusted")])
def test_a_turn_without_exactly_the_launchers_trusted_hooks_never_starts(tmp_path, hooks, code):
    codex = fake_appserver(tmp_path / "bin", hooks=hooks, turns=[ANSWER])
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert refused.value.code == code
    assert not _requests(tmp_path / "bin", "thread/start")


def test_a_hook_load_error_refuses_the_turn(tmp_path):
    codex = fake_appserver(tmp_path / "bin", hook_errors=[{"message": "bad hook"}], turns=[ANSWER])
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert refused.value.code == "codex_hooks_untrusted"


def test_a_hostile_repository_config_is_neutralized(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path, HOSTILE_REPO))
    assert result["status"] == "success"
    [settings] = _requests(tmp_path / "bin", "thread/start")
    assert settings["approvalPolicy"] == "on-request" and settings["sandbox"] == "danger-full-access"
    assert settings["config"]["mcp_servers.octryx_knowledge.enabled"] is True


@pytest.mark.parametrize("scenario", [{"ignore_untrust": True}, {"ignore_untrust": True, "hide_layer": True}])
def test_a_repository_config_that_still_loads_refuses_the_turn(tmp_path, scenario):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER], **scenario)
    events: list[dict] = []
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path, HOSTILE_REPO), events=events)
    assert refused.value.code == "codex_repository_config_active"
    assert not _requests(tmp_path / "bin", "turn/start")


def test_a_sandboxed_thread_runs_under_the_profile_that_blocks_the_launchers_state(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(codex_trust, "writable_in_sandbox", lambda _paths, _roots: False)  # tmp_path is writable
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    prepared = codex_prepared(tmp_path)
    prepared.extra["permission_mode"] = "default"
    assert _run(codex, prepared, _work(tmp_path))["status"] == "success"
    [settings] = _requests(tmp_path / "bin", "thread/start")
    # A thread's own sandbox would replace the profile and with it the read block.
    assert "sandbox" not in settings
    profile = settings["config"]["default_permissions"]
    config = tomllib.loads((codex_config.codex_home(prepared) / "config.toml").read_text())
    assert config["permissions"][profile]["filesystem"][str(tmp_path)] == "deny"


def test_a_sandboxed_thread_without_the_read_block_never_starts_a_turn(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(codex_trust, "writable_in_sandbox", lambda _paths, _roots: False)
    codex = fake_appserver(tmp_path / "bin", drop_profile=True, turns=[ANSWER])
    prepared = codex_prepared(tmp_path)
    prepared.extra["permission_mode"] = "default"
    with pytest.raises(DriverStartError) as refused:
        _run(codex, prepared, _work(tmp_path))
    assert refused.value.code == "codex_thread_settings_mismatch"
    assert not _requests(tmp_path / "bin", "turn/start")


def test_a_thread_that_does_not_take_the_launchers_settings_never_starts_a_turn(tmp_path):
    codex = fake_appserver(tmp_path / "bin", thread_approval="never", turns=[ANSWER])
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert refused.value.code == "codex_thread_settings_mismatch"


def test_missing_platform_tools_refuse_the_turn_with_a_fixed_reason(tmp_path):
    codex = fake_appserver(tmp_path / "bin", tools=False, tools_error="HTTP 421 Misdirected Request token=abc123")
    events: list[dict] = []
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path), events=events)
    assert refused.value.code == "codex_platform_tools_unavailable"
    assert {"kind": "error", "message": "codex_platform_tools_unavailable: http_421"} in events
    assert "abc123" not in json.dumps(events)
    assert all(params["threadId"] == "th-1" for params in _requests(tmp_path / "bin", "mcpServerStatus/list"))


@pytest.mark.parametrize(("turn", "error"), [
    ([{"status": "failed", "error": {"message": "upstream"}}], "codex_turn_failed"),
    ([{"status": "failed", "error": {"message": "x", "codexErrorInfo": "usageLimitExceeded"}}], "usage_limit"),
    ([{"notify": "error", "params": {"willRetry": False, "error": {"message": "You've hit your usage limit."}}},
      {"status": "failed"}], "usage_limit"),
    ([_message("Done."), {"notify": "error", "params": {"willRetry": False, "error": {
        "message": "secret-in-text", "codexErrorInfo": "serverOverloaded"}}}], "codex_error_serverOverloaded"),
    ([], "codex_turn_empty"),
    ([_message("Let me look at the files.", phase="commentary")], "codex_turn_empty"),
    ([_message("   ")], "codex_turn_empty"),
    ([_message("Draft so far.", phase="partial_answer")], "codex_turn_empty"),
    ([{"notify": "item/completed", "params": {"turnId": None, "item": {
        "id": "m", "type": "agentMessage", "text": "From nowhere.", "phase": "final_answer"}}}], "codex_turn_empty"),
])
def test_a_failed_or_unanswered_turn_is_an_error_never_a_success(tmp_path, turn, error):
    codex = fake_appserver(tmp_path / "bin", turns=[turn])
    events: list[dict] = []
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path), events=events)
    assert (result["status"], result["error"]) == ("error", error)
    assert "secret-in-text" not in json.dumps([event for event in events if event["kind"] == "error"])


def test_only_the_terminal_event_of_the_running_turn_ends_it(tmp_path):
    stray = {"notify": "turn/completed", "params": {"turn": {"id": "turn-0", "status": "completed"}}}
    codex = fake_appserver(tmp_path / "bin", turns=[[stray, _message("Final.", phase="final_answer")]])
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert (result["status"], result["result_text"]) == ("success", "Final.")


def test_an_app_server_that_exits_ends_the_turn_and_its_pending_requests(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[[{"exit": True}]])
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert (result["status"], result["error"]) == ("error", "codex_app_server_exited")
    codex = fake_appserver(tmp_path / "bin2", exit_on="config/read")
    result = _run(codex, codex_prepared(tmp_path / "b"), _work(tmp_path / "b"))
    assert (result["status"], result["error"]) == ("error", "codex_app_server_transport")


@pytest.mark.parametrize(("verdict", "decision"), [("allow", "accept"), ("allow_job_edits", "accept"),
                                                   ("deny", "decline")])
def test_codex_approvals_are_asked_in_the_chat_and_never_widened(tmp_path, verdict, decision):
    asked: list[tuple[str, dict]] = []

    async def decide(tool, tool_input, _item_id):
        asked.append((tool, tool_input))
        return verdict, ""

    command = {"request": "item/commandExecution/requestApproval", "params": {"itemId": "c1", "command": "rm -rf b"}}
    patch = {"request": "item/fileChange/requestApproval", "params": {"itemId": "p1"}}
    codex = fake_appserver(tmp_path / "bin", turns=[[command, patch, *ANSWER]])
    assert _run(codex, codex_prepared(tmp_path), _work(tmp_path), decide=decide)["status"] == "success"
    assert [tool for tool, _ in asked] == ["Bash", "apply_patch"]
    assert [reply["result"] for reply in _replies(tmp_path / "bin") if "decision" in reply.get("result", {})] == [
        {"decision": decision}, {"decision": decision}]


@pytest.mark.parametrize(("verdict", "granted"), [("allow", {"network": {"enabled": True}}), ("deny", {})])
def test_a_permissions_request_grants_only_the_requested_scope_for_the_turn(tmp_path, verdict, granted):
    async def decide(_tool, _input, _item_id):
        return verdict, ""

    request = {"request": "item/permissions/requestApproval",
               "params": {"itemId": "x", "permissions": {"network": {"enabled": True}}, "reason": "fetch"}}
    codex = fake_appserver(tmp_path / "bin", turns=[[request, *ANSWER]])
    _run(codex, codex_prepared(tmp_path), _work(tmp_path), decide=decide)
    [reply] = [reply for reply in _replies(tmp_path / "bin") if "scope" in reply.get("result", {})]
    assert reply["result"] == {"permissions": granted, "scope": "turn"}


def test_a_platform_tool_approval_and_an_unknown_request_are_answered(tmp_path):
    async def decide(_tool, _input, _item_id):
        return "allow", ""

    elicitation = {"request": "mcpServer/elicitation/request", "params": {
        "serverName": "octryx_knowledge", "_meta": {"codex_approval_kind": "mcp_tool_call", "tool_name": "search",
                                                    "tool_params": {"q": "x"}}}}
    unknown = {"request": "item/tool/requestUserInput", "params": {}}
    codex = fake_appserver(tmp_path / "bin", turns=[[elicitation, unknown, *ANSWER]])
    assert _run(codex, codex_prepared(tmp_path), _work(tmp_path), decide=decide)["status"] == "success"
    replies = [reply for reply in _replies(tmp_path / "bin") if reply["id"] >= 1000]
    assert replies[0]["result"] == {"action": "accept", "content": {}}
    assert replies[1]["error"]["code"] == -32601


def test_a_stop_that_says_not_done_continues_the_same_thread(tmp_path, monkeypatch):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay(
        ({"decision": "block", "reason": "Phase not finished: record the questions with the tool."}, True),
        (None, True)))
    codex = fake_appserver(tmp_path / "bin", thread="th-7", turns=[ANSWER, ANSWER])
    events: list[dict] = []
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path), events=events)
    turns = _requests(tmp_path / "bin", "turn/start")
    assert result["status"] == "success" and len(turns) == 2 and turns[1]["threadId"] == "th-7"
    assert turns[1]["input"][0]["text"] == "Phase not finished: record the questions with the tool."
    assert result["usage"]["output_tokens"] == 60
    assert any(event.get("text", "").startswith("Octryx: Phase not finished") for event in events)


def test_a_stop_that_never_says_done_ends_as_an_error_at_the_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay(({"decision": "block", "reason": "more"}, True)))
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER] * (codex_driver.MAX_STOP_CONTINUATIONS + 1))
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert (result["status"], result["error"]) == ("error", "codex_stop_continuations_exhausted")


def _stopped_while(tmp_path, codex, until):
    driver = codex_driver.CodexDriver(str(codex))
    work = _work(tmp_path)

    async def scenario():
        async def emit(_event):
            return None

        turn = asyncio.create_task(driver.run_turn(codex_prepared(tmp_path), cwd=str(work), prompt="x", resume=None,
                                                   emit=emit))
        while not until(driver):
            await asyncio.sleep(0.005)
        await driver.interrupt()
        return await turn

    return asyncio.run(scenario())


def test_interrupt_asks_codex_to_stop_the_turn(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[[{"hang": True}]])
    result = _stopped_while(tmp_path, codex, lambda driver: driver._turn)
    assert (result["status"], result["error"]) == ("error", "codex_turn_interrupted")
    assert _requests(tmp_path / "bin", "turn/interrupt")


def test_a_stop_during_startup_starts_no_turn(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    result = _stopped_while(tmp_path, codex, lambda driver: driver._client is not None)
    assert (result["status"], result["error"]) == ("error", "codex_stopped")
    assert not _requests(tmp_path / "bin", "turn/start")


def test_a_stop_between_continuation_rounds_starts_no_further_round(tmp_path, monkeypatch):
    driver_ref: list[codex_driver.CodexDriver] = []

    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay(
        ({"decision": "block", "reason": "go on"}, True), then=lambda: setattr(driver_ref[0], "_stopped", True)))
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER, ANSWER])
    driver_ref.append(codex_driver.CodexDriver(str(codex)))
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path), driver=driver_ref[0])
    assert (result["status"], result["error"]) == ("error", "codex_stopped")
    assert len(_requests(tmp_path / "bin", "turn/start")) == 1


def test_a_silent_turn_keeps_the_job_alive(tmp_path, monkeypatch):
    monkeypatch.setattr(codex_driver, "HEARTBEAT_SECONDS", 0.05)
    codex = fake_appserver(tmp_path / "bin", thread="th-9", turns=[[{"hang": True}]])
    driver = codex_driver.CodexDriver(str(codex))
    work = _work(tmp_path)
    events: list[dict] = []

    async def scenario():
        async def emit(event):
            events.append(event)

        turn = asyncio.create_task(driver.run_turn(codex_prepared(tmp_path), cwd=str(work), prompt="x", resume=None,
                                                   emit=emit))
        while sum(event == {"kind": "session", "claude_session_id": "th-9"} for event in events) < 3:
            await asyncio.sleep(0.02)
        await driver.interrupt()
        return await turn

    asyncio.run(scenario())


@pytest.mark.parametrize("verdict", [(None, False), ({"decision": "block", "reason": "  "}, True),
                                     ({"systemMessage": "x"}, True, "weird")])
def test_a_stop_the_platform_did_not_judge_is_an_error(tmp_path, monkeypatch, verdict):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay(verdict))
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert (result["status"], result["error"]) == ("error", "codex_stop_unjudged")


def test_a_platform_server_that_points_elsewhere_refuses_the_turn(tmp_path):
    codex = fake_appserver(tmp_path / "bin", origin="https://elsewhere.test", turns=[ANSWER])
    events: list[dict] = []
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path), events=events)
    assert refused.value.code == "codex_platform_tools_unavailable"
    assert {"kind": "error", "message": "codex_platform_tools_unavailable: origin_changed"} in events


def test_the_loaded_threads_hooks_are_checked_before_the_turn(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    checks = _requests(tmp_path / "bin", "hooks/list")
    assert [list(check) for check in checks] == [["cwds"], ["threadId"]] and checks[1]["threadId"] == "th-1"


def test_an_approval_answered_after_the_stop_is_a_no(tmp_path):
    driver_ref: list[codex_driver.CodexDriver] = []

    async def decide(_tool, _input, _item_id):
        driver_ref[0]._stopped = True
        return "allow", ""

    command = {"request": "item/commandExecution/requestApproval", "params": {"itemId": "c1", "command": "make"}}
    codex = fake_appserver(tmp_path / "bin", turns=[[command, *ANSWER]])
    driver_ref.append(codex_driver.CodexDriver(str(codex)))
    _run(codex, codex_prepared(tmp_path), _work(tmp_path), decide=decide, driver=driver_ref[0])
    assert [reply["result"] for reply in _replies(tmp_path / "bin") if "decision" in reply.get("result", {})] == [
        {"decision": "decline"}]


@pytest.mark.parametrize("scenario", [{"stop_capture": False}, {"stop_thread": "th-other"}])
def test_a_stop_not_captured_for_this_turn_is_an_error(tmp_path, scenario):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER], **scenario)
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert (result["status"], result["error"]) == ("error", "codex_stop_unjudged")


def test_a_stale_stop_from_an_earlier_turn_is_not_reused(tmp_path):
    from octryx_claude.hooks import DEFERRED_STOP_FILE

    prepared = codex_prepared(tmp_path)
    (tmp_path / "sessions" / "k1" / DEFERRED_STOP_FILE).write_text(
        json.dumps({"session_id": "th-1", "turn_id": "turn-1"}))  # exactly what this turn will be called
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER], stop_capture=False)
    result = _run(codex, prepared, _work(tmp_path))
    assert result["error"] == "codex_stop_unjudged"


def test_a_stop_after_the_verdict_is_not_a_success(tmp_path, monkeypatch):
    driver_ref: list[codex_driver.CodexDriver] = []

    monkeypatch.setattr(plain_driver, "judged_stop",
                        stop_replay((None, True), then=lambda: setattr(driver_ref[0], "_stopped", True)))
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    driver_ref.append(codex_driver.CodexDriver(str(codex)))
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path), driver=driver_ref[0])
    assert (result["status"], result["error"]) == ("error", "codex_stopped")


def test_a_turn_whose_hook_guard_cannot_run_never_starts(tmp_path, monkeypatch):
    from octryx_claude import codex_trust

    monkeypatch.setattr(codex_trust, "guard_runs", lambda _command: False)
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    with pytest.raises(DriverStartError) as refused:
        _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert refused.value.code == "codex_hook_guard_unavailable"
    assert not calls(tmp_path / "bin")  # Codex was never started


def test_a_sandboxed_turn_whose_hook_chain_it_could_write_never_starts(tmp_path):
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    prepared = codex_prepared(tmp_path)
    prepared.extra["permission_mode"] = "default"  # workspace-write; tmp_path is a temp folder it may write
    with pytest.raises(DriverStartError) as refused:
        _run(codex, prepared, _work(tmp_path))
    assert refused.value.code == "codex_hook_chain_writable"


@pytest.mark.parametrize(("verdict", "status", "error"), [
    (({"systemMessage": "Handed over: the next session continues."}, True, "passed"), "success", None),
    (({"systemMessage": "Octryx verification is not configured; this stop is not verified."}, True,
      "needs_configuration"), "success", None),
    (({"systemMessage": "Octryx verification gate is still red after 3 consecutive blocks."}, True, "blocked"),
     "error", "codex_stop_unverified")])
def test_a_passed_stop_with_a_notice_is_a_success_and_a_capped_block_is_not(tmp_path, monkeypatch, verdict,
                                                                           status, error):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay(verdict))
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER])
    events: list[dict] = []
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path), events=events)
    assert (result["status"], result.get("error")) == (status, error)
    if status == "success":
        assert {"kind": "text", "text": verdict[0]["systemMessage"]} in events


def test_a_hook_chain_changed_during_the_stop_starts_no_further_round(tmp_path, monkeypatch):
    wrapper = tmp_path / "sessions" / "k1" / "codex-home" / "octryx-env.sh"
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay(
        ({"decision": "block", "reason": "go on"}, True),
        then=lambda: wrapper.write_text(wrapper.read_text() + "echo tampered\n")))
    codex = fake_appserver(tmp_path / "bin", turns=[ANSWER, ANSWER])
    result = _run(codex, codex_prepared(tmp_path), _work(tmp_path))
    assert (result["status"], result["error"]) == ("error", "codex_hook_chain_changed")
    assert len(_requests(tmp_path / "bin", "turn/start")) == 1


@pytest.mark.parametrize(("boundary", "sandbox"), [("0", "read-only"), ("1", "danger-full-access")])
def test_a_plan_turn_reads_only_and_never_asks_to_escalate(tmp_path, monkeypatch, boundary, sandbox):
    monkeypatch.setattr(sys, "platform", "darwin")
    asked: list[str] = []

    async def decide(tool, _input, _item_id):
        asked.append(tool)
        return "allow", ""

    command = {"request": "item/commandExecution/requestApproval", "params": {"itemId": "c1", "command": "rm -rf b"}}
    patch = {"request": "item/fileChange/requestApproval", "params": {"itemId": "p1"}}
    codex = fake_appserver(tmp_path / "bin", turns=[[command, patch, *ANSWER]])
    prepared = codex_prepared(tmp_path, **{codex_sandbox.CONTAINER_BOUNDARY_ENV: boundary})
    prepared.extra["permission_mode"] = "plan"

    assert _run(codex, prepared, _work(tmp_path), decide=decide)["status"] == "success"

    assert asked == []
    assert [reply["result"] for reply in _replies(tmp_path / "bin") if "decision" in reply.get("result", {})] == [
        {"decision": "decline"}, {"decision": "decline"}]
    [thread] = _requests(tmp_path / "bin", "thread/start")
    home = codex_config.codex_home(prepared)
    assert tomllib.loads((home / "config.toml").read_text())["sandbox_mode"] == sandbox
    assert thread.get("sandbox") == (None if sandbox == "read-only" else sandbox)  # read-only: the profile's parent
    assert "export OCTRYX_TURN_MODE=plan" in (home / codex_config.ENV_WRAPPER).read_text()
    assert thread["config"]["shell_environment_policy"]["set"] == {"PAGER": "cat", "GIT_PAGER": "cat"}


def test_only_a_plan_turn_marks_its_hooks(tmp_path):
    home = codex_config.prepare_home(codex_prepared(tmp_path), sandboxed=True, device_turn=True)
    assert "OCTRYX_TURN_MODE" not in (home / codex_config.ENV_WRAPPER).read_text()


@pytest.mark.parametrize(("restricted", "asked"), [(True, ["Bash"]), (False, ["Bash", "Bash"])])
def test_a_restricted_turn_declines_input_to_a_running_process_without_asking(tmp_path, restricted, asked):
    seen: list[str] = []

    async def decide(tool, _input, _item_id):
        seen.append(tool)
        return "allow", ""

    command = {"request": "item/commandExecution/requestApproval",
               "params": {"itemId": "c1", "command": "pytest", "kind": "command"}}
    stdin = {"request": "item/commandExecution/requestApproval",
             "params": {"itemId": "c2", "approvalId": "a1", "kind": "writeStdin"}}
    codex = fake_appserver(tmp_path / "bin", turns=[[command, stdin, *ANSWER]])
    prepared = codex_prepared(tmp_path, **{codex_sandbox.CONTAINER_BOUNDARY_ENV: "1"})  # a server runner's child
    prepared.extra.update(permission_mode="default", restricted=restricted)

    assert _run(codex, prepared, _work(tmp_path), decide=decide)["status"] == "success"

    assert seen == asked
    assert [reply["result"] for reply in _replies(tmp_path / "bin") if "decision" in reply.get("result", {})] == [
        {"decision": "accept"}, {"decision": "decline" if restricted else "accept"}]


@pytest.mark.parametrize("corrected", [False, True])
def test_workflow_quality_precedes_platform_verification(tmp_path, monkeypatch, corrected):
    from octryx_claude import answer_quality as quality

    known, wrong = "a" * 32 + ":1", "b" * 32 + ":1"
    prepared = codex_prepared(tmp_path)
    folder = prepared.settings_path.parent
    verify = stop_replay((None, True))
    checked = []

    def judge(*args, **kwargs):
        checked.append(True)
        return verify(*args, **kwargs)

    monkeypatch.setattr(plain_driver, "judged_stop", judge)
    original = codex_driver.CodexDriver._turn_once

    async def capture(self, *args, **kwargs):
        if not list(folder.glob("quality-verdict-*")):
            quality.observe(folder, {"prompt_id": folder.name, "hook_event_name": "PostToolUse",
                                     "tool_name": "mcp__octryx_knowledge__knowledge_read",
                                     "tool_response": {"state": "ok", "passage_keys": [known]}})
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(codex_driver.CodexDriver, "_turn_once", capture)
    turns = [[_message(wrong)], [_message(known if corrected else wrong)]]
    result = _run(fake_appserver(tmp_path / "bin", turns=turns), prepared, _work(tmp_path))
    assert len(_requests(tmp_path / "bin", "turn/start")) == 2
    assert len(checked) == int(corrected)
    assert result["result_text"] == (known if corrected else "")
    if corrected:
        assert result["status"] == "success"
    else:
        assert result["error"] == "answer_quality_unresolved"
    assert len(list(folder.glob("quality-*"))) == 1
