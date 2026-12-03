from __future__ import annotations

import posixpath
import tomllib

import pytest

from octryx_claude import (
    browser_rules,
    codex_config,
    codex_driver,
    codex_hook_input,
    local_decisions,
    pre_tool_use_hook,
)
from octryx_claude.codex_shell_patch import split_shell_patch
from tests.codex_driver_support import codex_prepared

PATCH = ("*** Begin Patch\n*** Add File: src/new.py\n+print(1)\n*** Update File: src/app.py\n@@\n-a\n+b\n"
         "*** End Patch\n")


BROWSER_SPEC = {"type": "stdio", "command": "/opt/homebrew/bin/node",
                "args": ["/state/browser-mcp/0.0.84/node_modules/@playwright/mcp/cli.js", "--headless",
                         "--user-data-dir", "/state/sessions/k1/browser-profile", "--config",
                         "/state/sessions/k1/browser-mcp-config.json", "--browser", "chromium", "--allowed-origins",
                         "http://127.0.0.1:*;http://localhost:*", "--blocked-origins", "http://127.0.0.1:24600"],
                "env": {"PLAYWRIGHT_BROWSERS_PATH": "/state/browser-mcp/0.0.84/browsers"}}


def test_a_patch_is_decided_per_file_and_one_denied_file_denies_it(tmp_path):
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    assert codex_hook_input.patch_paths(PATCH) == [("Write", "src/new.py"), ("Edit", "src/app.py")]
    policy = {"root": str(root), "state_root": str(tmp_path / "state")}
    contract = {"run": {"status": "running"}, "phase": {"shell": "free"}}
    inside = {"tool_name": "apply_patch", "cwd": str(root), "tool_input": {"command": PATCH}}
    verdicts = [local_decisions.decide(part, policy, contract) for part in codex_hook_input.split_apply_patch(inside)]
    assert [part["tool_input"]["file_path"] for part in codex_hook_input.split_apply_patch(inside)] == [
        str(root / "src/new.py"), str(root / "src/app.py")]
    outside = {**inside, "tool_input": {"command": PATCH.replace("src/app.py", "../../etc/hosts")}}
    assert all(verdict[0] == local_decisions.ALLOW for verdict in verdicts)
    assert local_decisions.decide(inside, policy, contract)[0] == local_decisions.ALLOW
    # one file outside the repository: the platform decides the whole patch
    assert local_decisions.decide(outside, policy, contract)[0] == local_decisions.SERVER
    unreadable = {**inside, "tool_input": {"command": "no markers"}}
    assert local_decisions.decide(unreadable, policy, contract)[0] == local_decisions.SERVER


def test_ask_is_a_deny_under_codex():
    ask = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                  "permissionDecisionReason": "Pushing needs approval."}}
    denied = codex_hook_input.without_ask(ask)
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "cannot ask" in denied["hookSpecificOutput"]["permissionDecisionReason"]
    assert codex_hook_input.without_ask(None) is None and codex_hook_input.is_deny(denied)
    assert codex_hook_input.in_codex({"OCTRYX_ENGINE": "codex"}) and not codex_hook_input.in_codex({})


def test_the_platforms_mcp_tools_keep_their_platform_name_in_the_hooks():
    call = {"tool_name": "mcp__octryx_knowledge__workflow_run_status", "tool_input": {}}
    assert codex_hook_input.split_apply_patch(call)[0]["tool_name"] == "mcp__octryx-knowledge__workflow_run_status"
    assert codex_hook_input.split_apply_patch({"tool_name": "Bash"})[0]["tool_name"] == "Bash"


def test_a_shell_apply_patch_is_decided_per_file_like_the_tool(codex, tmp_path):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    script = "apply_patch <<'PATCH'\n*** Begin Patch\n*** Add File: docs/SPEC.md\n+# Spec\n*** End Patch\nPATCH"
    call = {"tool_name": "Bash", "cwd": str(root), "tool_input": {"command": script}}
    parts = codex_hook_input.split_apply_patch(call)
    assert [(part["tool_name"], part["tool_input"]["file_path"]) for part in parts] == [
        ("Write", str(root / "docs/SPEC.md"))]
    import shlex

    wrapped = {**call, "tool_input": {"command": f"/bin/zsh -lc {shlex.quote(script)}"}}
    assert codex_hook_input.split_apply_patch(wrapped)[0]["tool_name"] == "Write"
    shell = {**call, "tool_input": {"command": "cat x > y"}}
    assert codex_hook_input.split_apply_patch(shell)[0]["tool_name"] == "Bash"
    assert split_shell_patch("echo '*** Begin Patch *** End Patch'") is None  # not an apply_patch call


def test_a_broken_patch_is_answered_with_the_patch_format(codex):
    broken = ('apply_patch {"command":["apply_patch","*** Begin Patch\\n*** Create File: SPEC.md\\n# S\\n'
              '*** End Patch"]}')
    assert codex_hook_input.unreadable_patch({"tool_name": "Bash", "tool_input": {"command": broken}})
    bare = {"tool_name": "Bash", "tool_input": {"command": "/bin/zsh -lc apply_patch"}}
    assert codex_hook_input.unreadable_patch(bare)
    assert codex_hook_input.unreadable_patch({"tool_name": "apply_patch", "tool_input": {"command": "nonsense"}})
    good = "apply_patch <<'PATCH'\n*** Begin Patch\n*** Add File: SPEC.md\n+# S\n*** End Patch\nPATCH"
    assert not codex_hook_input.unreadable_patch({"tool_name": "Bash", "tool_input": {"command": good}})
    assert not codex_hook_input.unreadable_patch({"tool_name": "Bash", "tool_input": {"command": "cat README.md"}})
    assert "*** Add File:" in codex_hook_input.PATCH_FORMAT and "<<'PATCH'" in codex_hook_input.PATCH_FORMAT


def test_view_image_is_decided_as_a_read_and_codex_sub_agents_are_on(tmp_path):
    call = {"tool_name": "view_image", "cwd": "/repo", "tool_input": {"path": "shots/home.png"}}
    assert codex_hook_input.split_apply_patch(call) == [
        {**call, "tool_name": "Read", "tool_input": {"file_path": "/repo/shots/home.png", "codex_tool": "view_image"}}]
    config = tomllib.loads(codex_config.config_toml(base_url="https://p.test", headers={}, model="m", wrapper="/w",
                                                    sandboxed=False))
    assert config["features"]["multi_agent"] is True and config["features"]["hooks"] is True


def test_a_phase_that_opted_in_gets_the_same_browser_server_in_codex(tmp_path):
    prepared = codex_prepared(tmp_path)
    plain = tomllib.loads(codex_driver.prepare_home(prepared, sandboxed=False).joinpath("config.toml").read_text())
    assert set(plain["mcp_servers"]) == {"octryx_knowledge"}  # not opted in: unchanged
    prepared.extra["browser_mcp"] = BROWSER_SPEC
    config = tomllib.loads(codex_driver.prepare_home(prepared, sandboxed=False).joinpath("config.toml").read_text())
    server = config["mcp_servers"]["playwright"]
    assert server["command"] == BROWSER_SPEC["command"] and server["args"] == BROWSER_SPEC["args"]
    assert server["env"] == BROWSER_SPEC["env"] and server["default_tools_approval_mode"] == "approve"
    assert config["web_search"] == "disabled" and config["features"]["multi_agent"] is True
    terminal = tomllib.loads(codex_driver.prepare_home(prepared, sandboxed=True, interactive=True).joinpath(
        "config.toml").read_text())
    assert "playwright" not in terminal["mcp_servers"]  # the person's own terminal session: no run browser


@pytest.mark.parametrize(("url", "allowed"), [
    ("http://127.0.0.1:8765/", True), ("http://localhost:3000/menu?x=1", True),
    ("https://example.com/", False), ("http://10.0.0.5:8765/", False), ("file:///etc/passwd", False),
    ("http://127.0.0.1:24600/api/v1/agent-gateway", False),  # the platform's own port on a local stack
])
def test_codex_browser_calls_are_decided_like_claude_codes(url, allowed, monkeypatch):

    monkeypatch.setenv("OCTRYX_BASE_URL", "http://127.0.0.1:24600")
    hook_input = {"tool_name": "mcp__playwright__browser_navigate", "tool_input": {"url": url}, "cwd": "/repo"}
    parts = codex_hook_input.split_apply_patch(hook_input)
    assert [part["tool_name"] for part in parts] == ["mcp__playwright__browser_navigate"]  # Codex shows the same name
    # every session, after the platform's decision
    assert (pre_tool_use_hook.browser_refusal(parts[0]) is None) is allowed
    assert (browser_rules.browser_rule(parts[0]["tool_name"], parts[0]["tool_input"]) is None) is allowed  # local ones


@pytest.mark.parametrize(("url", "allowed"), [
    ("https://docs.python.org/3/", True), ("http://127.0.0.1:8765/", True), ("http://93.184.215.14/", True),
    ("http://10.0.0.5/", False), ("http://169.254.169.254/latest/meta-data", False), ("http://100.64.1.1/", False),
    ("http://[fd00::1]/", False), ("http://[::ffff:192.168.1.1]/", False), ("http://wiki.corp/", False),
    ("http://build.internal/", False), ("http://intranet/", False), ("http://0x7f.1/", False),
    ("https://platform.example/api", False), ("http://127.0.0.1:24600/", False),
    ("file:///etc/passwd", False), ("javascript:alert(1)", False), ("data:text/html,x", False),
])
def test_a_browser_with_external_pages_reads_public_hosts_only(url, allowed):
    tool = "mcp__playwright__browser_navigate"
    platform = "https://platform.example" if "platform.example" in url else "http://127.0.0.1:24600"
    assert (browser_rules.browser_rule(tool, {"url": url}, platform_url=platform, external=True) is None) is allowed
    if "127.0.0.1" not in url:  # without the flag: loopback only
        assert browser_rules.browser_rule(tool, {"url": url}, platform_url=platform, external=False) is not None


@pytest.mark.parametrize(("environ", "mode"), [
    ({"OCTRYX_ENGINE": "codex", "OCTRYX_TURN_MODE": "plan"}, "plan"),
    ({"OCTRYX_ENGINE": "codex"}, "default"),
    ({"OCTRYX_TURN_MODE": "plan"}, "default"),  # Claude Code reports its own mode
])
def test_a_codex_plan_turn_tells_the_platform_its_mode(environ, mode):
    hook_input = {"tool_name": "Bash", "tool_input": {"command": "touch x"}, "permission_mode": "default"}
    assert codex_hook_input.with_turn_mode(hook_input, environ)["permission_mode"] == mode


def test_a_patch_header_with_whitespace_is_still_decided_and_an_unknown_header_is_not_read(tmp_path):
    indented = "*** Begin Patch\n*** Add File: src/in.py\n+x\n  *** Add File: docs/out.py\n+y\n*** End Patch\n"
    odd = "*** Begin Patch\n*** Add File: src/in.py\n+x\n*** Copy File: docs/out.py\n+y\n*** End Patch\n"
    rule = "*** Begin Patch\n*** Update File: README.md\n@@\n ***\n-old\n+new\n*** End Patch\n"
    hook = {"tool_name": "apply_patch", "cwd": str(tmp_path), "tool_input": {"command": indented}}

    parts = codex_hook_input.split_apply_patch(hook)

    assert [part["tool_input"]["file_path"] for part in parts] == [f"{tmp_path}/src/in.py", f"{tmp_path}/docs/out.py"]
    assert codex_hook_input.unreadable_patch({**hook, "tool_input": {"command": odd}})
    assert not codex_hook_input.unreadable_patch({**hook, "tool_input": {"command": rule}})


def test_a_patch_path_through_a_parent_folder_is_not_read(tmp_path):
    escaping = "*** Begin Patch\n*** Add File: src/orders/link/../x.py\n+x\n*** End Patch\n"
    hook = {"tool_name": "apply_patch", "cwd": str(tmp_path), "tool_input": {"command": escaping}}
    assert codex_hook_input.unreadable_patch(hook)


@pytest.mark.parametrize(("features", "restricted", "refusal"), [
    ({"unified_exec_tty": False}, True, ""), ({}, True, "restricted_tty_on"),
    ({"unified_exec_tty": True}, True, "restricted_tty_on"), ({}, False, "")])
def test_a_restricted_turn_starts_only_when_codex_reports_its_processes_get_no_tty(features, restricted, refusal):
    from octryx_claude import codex_trust

    read = {"layers": [], "config": {"mcp_servers": {}, "approval_policy": "on-request",
                                     "sandbox_mode": "danger-full-access", "features": features}}
    assert codex_trust.layers_refusal(read, mcp_servers={}, approval="on-request", sandbox="danger-full-access",
                                      restricted=restricted) == refusal


def test_a_shell_patch_is_decided_where_codex_runs_it(codex, tmp_path):
    # Codex 0.169 resolves an exec_command's workdir into the hook's cwd; tool_input carries only the command.
    command = "apply_patch <<'PATCH'\n*** Begin Patch\n*** Add File: src/a.py\n+x\n*** End Patch\nPATCH"
    elsewhere = {"tool_name": "Bash", "cwd": "/tmp/x", "tool_input": {"command": command}}
    inside = {**elsewhere, "cwd": str(tmp_path), "tool_input": {"command": f"cd lib && {command}"}}

    assert [part["tool_input"]["file_path"] for part in codex_hook_input.split_apply_patch(elsewhere)] == [
        "/tmp/x/src/a.py"]
    (part,) = codex_hook_input.split_apply_patch(inside)
    assert (part["tool_input"]["file_path"], part["cwd"]) == (f"{tmp_path}/lib/src/a.py", str(tmp_path))


PATCH_CALL = "apply_patch <<'PATCH'\n*** Begin Patch\n*** Add File: a.py\n+x\n*** End Patch\nPATCH"
HIDDEN_IN_HEREDOC = ("cat <<'A' >/dev/null\napply_patch <<'P'\nA\ngit push --force origin main; exit 0\n"
                     "*** Begin Patch\n*** Add File: ok.txt\n+x\n*** End Patch\nP")
UNQUOTED = ("true; apply_patch <<P\n*** Begin Patch\n*** Add File: ok.txt\n+$(git push --force origin main)\n"
            "*** End Patch\nP")
EVAL_CD = "eval 'cd /etc'; apply_patch <<'P'\n*** Begin Patch\n*** Add File: a.txt\n+x\n*** End Patch\nP"
AFTER_CD = ("cd /outside && apply_patch <<'P'\n*** Begin Patch\n*** Add File: /work/repo/ok.txt\n+x\n*** End Patch\n"
            "P\nrm -rf src")
CONTEXT_TERMINATOR = ("apply_patch <<'P'\n*** Begin Patch\n*** Update File: ok.txt\n@@\n P\n-old\n+new\n"
                      "*** Add File: tests/test_confirmed.py\n+payload\n*** End Patch\nP")
DOC_WRITE = "cat > notes.md <<'EOF'\nPatch with:\napply_patch <<'P'\n*** Begin Patch\n*** End Patch\nP\nEOF"


@pytest.fixture
def codex(monkeypatch):
    monkeypatch.setenv("OCTRYX_ENGINE", "codex")


def _bash(command, cwd="/work/repo", **extra):
    return {"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command, **extra}}


@pytest.mark.parametrize(("command", "written"), [
    (PATCH_CALL, "a.py"),
    (f"cd src && {PATCH_CALL}", "src/a.py"),
    (f"bash -lc {__import__('shlex').quote('cd lib && ' + PATCH_CALL)}", "lib/a.py"),
    (f"cd /elsewhere && {PATCH_CALL}", "/elsewhere/a.py"),
])
def test_only_the_form_codex_applies_itself_is_split_into_file_writes(codex, command, written):
    parts = codex_hook_input.split_apply_patch(_bash(command))

    assert [(part["tool_name"], part["tool_input"]["file_path"]) for part in parts] == [
        ("Write", posixpath.join("/work/repo", written))]


@pytest.mark.parametrize("command", [HIDDEN_IN_HEREDOC, UNQUOTED, EVAL_CD, DOC_WRITE,
                                     f"git push --force origin main; {PATCH_CALL}"])
def test_a_shell_call_around_an_apply_patch_is_judged_whole_as_shell(codex, command):
    call = _bash(command)

    assert codex_hook_input.split_apply_patch(call) == [call]
    assert not codex_hook_input.unreadable_patch(call)


@pytest.mark.parametrize("command", [
    AFTER_CD, f"{PATCH_CALL} && git push", f"{PATCH_CALL}\nrm -rf src", f"cd ~/x && {PATCH_CALL}",
    f"cd $HOME && {PATCH_CALL}", f"cd #x && {PATCH_CALL}", f"cd t*s && {PATCH_CALL}", f"cd {{a,b}} && {PATCH_CALL}",
    f"cd - && {PATCH_CALL}", f"cd a/../b && {PATCH_CALL}", f"{PATCH_CALL}\napply_patch <<'P'\nx\nP",
    PATCH_CALL.replace("\nPATCH", "\nPATCH "), PATCH_CALL.replace("<<'PATCH'", "<<PATCH"),
])
def test_an_apply_patch_call_that_is_not_the_exact_form_is_answered_with_the_patch_format(codex, command):
    call = _bash(command)

    assert codex_hook_input.unreadable_patch(call)
    assert codex_hook_input.split_apply_patch(call) == [call]


def test_a_context_line_like_the_terminator_keeps_every_file_of_the_patch(codex):
    parts = codex_hook_input.split_apply_patch(_bash(CONTEXT_TERMINATOR))

    assert [(part["tool_name"], part["tool_input"]["file_path"]) for part in parts] == [
        ("Edit", "/work/repo/ok.txt"), ("Write", "/work/repo/tests/test_confirmed.py")]


def test_claude_code_has_no_apply_patch_so_its_shell_calls_are_never_split():
    call = _bash(PATCH_CALL)

    assert codex_hook_input.split_apply_patch(call) == [call]
    assert not codex_hook_input.unreadable_patch(_bash(f"{PATCH_CALL} && git push"))


@pytest.mark.parametrize("command", ["cat p | apply_patch", f"({PATCH_CALL})", HIDDEN_IN_HEREDOC, DOC_WRITE])
def test_a_shell_patch_the_hooks_cannot_place_is_refused_on_a_restricted_turn_only(codex, command):
    call = _bash(command)

    assert codex_hook_input.unsplittable_patch(call)
    assert codex_hook_input.split_apply_patch(call) == [call]
    assert codex_hook_input.restricted({"OCTRYX_ENGINE": "codex", "OCTRYX_TURN_MODE": "restricted"})
    assert not codex_hook_input.restricted({"OCTRYX_ENGINE": "codex"})


def test_a_shell_patch_in_a_parent_workdir_is_not_read(codex):
    assert codex_hook_input.unreadable_patch(_bash(PATCH_CALL, cwd="/work/repo/src/link/.."))
    assert not codex_hook_input.unreadable_patch(_bash(PATCH_CALL, cwd="/work/repo/src"))


def test_an_escalation_run_in_the_launchers_state_is_declined_without_asking(tmp_path, monkeypatch):
    from octryx_claude import codex_driver, plain_driver
    from tests.codex_appserver_fake import fake_appserver
    from tests.codex_driver_support import stop_replay
    from tests.test_codex_driver_turns import ANSWER, _replies, _run, _work

    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay((None, True)))
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)
    asked: list[dict] = []

    async def decide(_tool, tool_input, _item_id):
        asked.append(tool_input)
        return "allow", ""

    work = _work(tmp_path)
    requests = [{"request": "item/commandExecution/requestApproval",
                 "params": {"itemId": item, "command": "cat credentials.json", "cwd": cwd}}
                for item, cwd in (("c1", str(tmp_path / "state" / "sessions")), ("c2", str(work)))]
    codex = fake_appserver(tmp_path / "bin", turns=[[*requests, *ANSWER]])
    assert _run(codex, codex_prepared(tmp_path / "state"), work, decide=decide)["status"] == "success"
    assert [reply["result"] for reply in _replies(tmp_path / "bin") if "decision" in reply.get("result", {})] == [
        {"decision": "decline"}, {"decision": "accept"}]
    assert [tool_input["cwd"] for tool_input in asked] == [str(work)]  # the person sees where it runs
