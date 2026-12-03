from app.services.agent_gateway.capability import capability_decision
from app.services.agent_gateway.capability_session import EffectiveCapability
from app.services.exec_policy.policy_config import DEFAULT_EXEC_POLICY_CONFIG
from app.services.workflow_runs.octryx.hooks import test_prefixes as prefixes_of
from app.services.workflow_runs.octryx.phase_rules import _mutates, _tool_decision
from app.services.workflow_runs.octryx.run_guard import noop_shell
from app.services.workflow_runs.octryx.tool_policy import _classified_while_idle

ROOT = "/work/repo"
HEREDOC = "cat >> tests/test_split.py <<'EOF'\ndef test_x():\n    assert True\nEOF"


def _hook(tool: str, command: str) -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": ROOT, "tool_input": {"command": command}}


def test_monitor_is_judged_like_bash_in_a_working_and_a_read_only_session():
    working = EffectiveCapability("change", "upgrade", "a1", ROOT)
    reading = EffectiveCapability("read_only", root=ROOT)

    decided = {(tool, cap.capability_class): capability_decision(cap, _hook(tool, command), DEFAULT_EXEC_POLICY_CONFIG,
                                                                 defaults={})
               for tool in ("Bash", "Monitor") for cap, command in ((working, "rm -rf / "),
                                                                         (reading, "touch notes.txt"))}

    assert {key: value.reason for key, value in decided.items()} == {
        ("Bash", "change"): "destructive_command", ("Monitor", "change"): "destructive_command",
        ("Bash", "read_only"): "capability_read_only", ("Monitor", "read_only"): "capability_read_only"}


def test_a_strict_phase_and_a_paused_run_judge_monitor_like_bash():
    phase = {"title": "Minimal fix", "capability_class": "code_change", "shell": "strict",
             "tools": {"allow": ["edit_workspace_file", "run_test_suite"], "deny": []},
             "path_rules": {"write": [], "create": [], "protect_confirmed_tests": True}}

    strict = [_tool_decision(phase, tool, HEREDOC, prefixes_of(None), defaults={}) for tool in ("Bash", "Monitor")]

    assert [decided.decision for decided in strict] == ["deny", "deny"]
    assert _mutates("Monitor", "touch notes.txt", DEFAULT_EXEC_POLICY_CONFIG)
    assert not _mutates("Monitor", "git status", DEFAULT_EXEC_POLICY_CONFIG)
    assert _classified_while_idle("Monitor")
    assert noop_shell("Monitor", {"command": "echo waiting"})


DOC_WRITE = ("cat > docs/PATCHING.md <<'EOF'\nPatch with:\napply_patch <<'PATCH'\n*** Begin Patch\n*** End Patch\n"
             "PATCH\nEOF")


def test_a_doc_write_that_shows_an_apply_patch_heredoc_is_judged_as_the_plain_write_it_is():
    working = EffectiveCapability("change", "upgrade", "a1", ROOT)
    phase = {"title": "Docs", "capability_class": "code_change",
             "tools": {"allow": ["edit_workspace_file"], "deny": []},
             "path_rules": {"write": [], "create": [], "protect_confirmed_tests": False}}

    assert capability_decision(working, _hook("Bash", DOC_WRITE), DEFAULT_EXEC_POLICY_CONFIG, defaults={}) is None
    decided = _tool_decision(phase, "Bash", DOC_WRITE, prefixes_of(None), defaults={})
    assert decided is not None and (decided.decision, decided.reason) == ("allow", "allowed_by_default")
