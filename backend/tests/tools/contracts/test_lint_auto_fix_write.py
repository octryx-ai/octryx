"""``lint_and_format_workspace`` is a read, but a call with ``auto_fix`` rewrites files and is governed as a write."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.services.tool_access_policy import tool_project_policy_decision
from app.services.tool_approval.rules import tool_approval_requirement
from app.tool_contracts.capability_requirements import tool_required_capability
from app.tool_contracts.context import ToolContext
from app.tool_contracts.metadata import get_tool_definition_metadata
from app.tools.registry import execute_tool, execute_tool_with_plugins

_LINT = "lint_and_format_workspace"
_READ_ONLY_PROJECT = {"tool_policy": {"mode": "read_only"}}
_APPROVE_WRITES = {"approval_policy": {"require_for_risks": ["write"]}}
_CHECK_PARAMS = ({}, {"auto_fix": False}, {"auto_fix": None})
_NON_BOOLEAN = ("true", "false", "", 1, 0, [], ["x"], {})


@pytest.fixture
def lint_runs(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    runs: list[bool] = []

    async def fake_lint(**kwargs: Any) -> dict[str, Any]:
        runs.append(kwargs["auto_fix"])
        return {"all_clean": True, "checks": []}

    monkeypatch.setattr("app.services.code_quality_service.lint_and_format_workspace", fake_lint)
    return runs


def _context(root: Path, capability: str | None = None, config: dict[str, Any] | None = None, **state: Any) -> ToolContext:
    run_capability = None
    if capability is not None:
        run_capability = {"class": capability, "enforced": True, "source": "test", "escalation_decision": None, **state}
    return ToolContext(user_id="u1", project_ids=[], roles=[], session_id="s1", project_config=config or {},
                       workspace_root=str(root), run_capability=run_capability)


@pytest.mark.asyncio
@pytest.mark.parametrize("execute", [execute_tool, execute_tool_with_plugins])
async def test_a_read_only_run_refuses_auto_fix_before_it_runs(execute, lint_runs, tmp_path: Path) -> None:
    result = await execute(_LINT, {"auto_fix": True}, _context(tmp_path, "read_only"))
    refusal = result["capability_refusal"]
    assert (refusal["run_capability"], refusal["required_capability"]) == ("read_only", "change")
    assert lint_runs == []


@pytest.mark.asyncio
async def test_a_read_only_project_refuses_auto_fix_before_it_runs(lint_runs, tmp_path: Path) -> None:
    result = await execute_tool(_LINT, {"auto_fix": True}, _context(tmp_path, config=_READ_ONLY_PROJECT))
    decision = result["policy_decision"]
    assert (decision["reason"], decision["risk"]) == ("change_tool_in_read_only_project", "write")
    assert lint_runs == []


@pytest.mark.asyncio
@pytest.mark.parametrize("params", _CHECK_PARAMS)
@pytest.mark.parametrize("config", [{}, _READ_ONLY_PROJECT, _APPROVE_WRITES])
async def test_a_plain_check_stays_a_read(params, config, lint_runs, tmp_path: Path) -> None:
    result = await execute_tool(_LINT, params, _context(tmp_path, "read_only", config))
    assert result["all_clean"] is True
    assert lint_runs == [False]


@pytest.mark.asyncio
async def test_a_change_run_may_auto_fix(lint_runs, tmp_path: Path) -> None:
    result = await execute_tool(_LINT, {"auto_fix": True}, _context(tmp_path, "change"))
    assert result["all_clean"] is True
    assert lint_runs == [True]


@pytest.mark.asyncio
@pytest.mark.parametrize("config, state", [(_APPROVE_WRITES, {}), ({}, {"chat_connector_writes": True})])
async def test_auto_fix_needs_the_approval_a_write_needs(config, state, lint_runs, tmp_path: Path) -> None:
    result = await execute_tool(_LINT, {"auto_fix": True}, _context(tmp_path, "change", config, **state))
    assert result["approval_required"] is True
    assert lint_runs == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", _NON_BOOLEAN)
async def test_a_non_boolean_auto_fix_never_runs(value: Any, lint_runs, tmp_path: Path) -> None:
    refused = await execute_tool(_LINT, {"auto_fix": value}, _context(tmp_path, "read_only"))
    assert refused["capability_refusal"]["required_capability"] == "change"
    invalid = await execute_tool(_LINT, {"auto_fix": value}, _context(tmp_path, "change"))
    assert "auto_fix" in invalid["error"]
    assert lint_runs == []


def test_the_answer_by_name_alone_is_unchanged() -> None:
    assert get_tool_definition_metadata(_LINT).risk == "read"
    assert tool_required_capability(_LINT) == "read_only"
    assert tool_project_policy_decision(_LINT, _READ_ONLY_PROJECT).allowed
    assert not tool_approval_requirement(_LINT, _APPROVE_WRITES).required


def test_the_argument_of_another_tool_changes_nothing() -> None:
    assert tool_required_capability("grep_workspace", {"auto_fix": True}) == "read_only"
    assert tool_project_policy_decision("grep_workspace", _READ_ONLY_PROJECT, {"auto_fix": True}).allowed
