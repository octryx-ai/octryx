from types import SimpleNamespace

from app.services.agent_gateway.gateway_point import gateway_query
from app.services.agent_gateway.native_equivalents import native_tool_denied
from app.services.agent_gateway.self_protection import self_protection_decision
from app.services.agent_gateway.tool_check import DECISION_DENY, evaluate_tool_check, shell_command
from app.services.devices.chat_confirmation import WRITE_TOOLS, tool_preview
from app.services.policy_evaluation.entities import principal_entities
from app.services.policy_evaluation.schema import ACTION_RUN_COMMAND
from app.services.workflow_checks.test_results import is_test_command
from tests.agent_gateway_hook_support import STATE_ROOT
from tests.services.policy_engine.test_policy_engine_equivalence import COMMANDS, _gateway


def test_every_shell_tool_reads_its_command_in_one_place():
    assert [shell_command(tool, {"command": "ls"}) for tool in ("Bash", "Monitor", "bash", "shell")] == ["ls"] * 4
    assert shell_command("shell", {"command": ["bash", "-lc", "git push origin main"]}) == "bash -lc 'git push origin main'"
    assert shell_command("exec_command", {"cmd": "ls"}) is None and shell_command("Write", {"command": "x"}) is None


def test_monitor_cannot_read_the_launchers_credentials():
    decided = self_protection_decision({"tool_name": "Monitor", "tool_input": {"command": f"cat {STATE_ROOT}/x.json"}},
                                       state_root=STATE_ROOT)
    assert decided is not None and decided.reason == "platform_credentials_protected"


def test_the_workspaces_command_rules_and_cedar_judge_monitor_like_bash():
    gateway = _gateway()
    principal, records = principal_entities("u1", roles=["member"], session_id="s1", profile="governed",
                                            client="octryx-claude")
    denied = []
    for command in COMMANDS:
        bash, monitor = ({"tool_name": tool, "tool_input": {"command": command}, "cwd": "/repo"}
                         for tool in ("Bash", "Monitor"))
        assert evaluate_tool_check(gateway, bash).decision == evaluate_tool_check(gateway, monitor).decision, command
        query = gateway_query(workspace_id="ws", gateway=gateway, hook_input=monitor, principal=principal,
                              principal_records=records)
        assert query.action == ACTION_RUN_COMMAND, command
        denied.append(evaluate_tool_check(gateway, monitor).decision == DECISION_DENY)
    assert any(denied)


def test_an_agents_bash_deny_confirmations_and_test_evidence_cover_monitor():
    assert native_tool_denied("Monitor", ["bash"]) == "bash"
    assert "Monitor" in WRITE_TOOLS and tool_preview("Monitor", {"command": "make deploy"}) == "make deploy"
    assert is_test_command(SimpleNamespace(name="Monitor", params={"command": "pytest -q tests/test_x.py"}))
