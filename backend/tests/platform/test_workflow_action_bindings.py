"""The host supplies the adapters. Workflows retain their routing and authorization context."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.runtime_lifecycle import get_platform_runtime
from app.services.pr_review_bot.actions import HANDLERS
from app.services.workflow_run_contracts.actions import FAILED, SUCCEEDED, ToolOutcome
from app.services.workflow_runs.platform.dispatch import dispatch_prepared
from app.services.workflow_runs.platform_actions import _typed
from app.tools import registry, registry_governance
from app.workflow_host import build_workflow_actions


def test_host_registers_all_review_actions_in_a_read_only_snapshot() -> None:
    actions = build_workflow_actions()
    assert actions.tools is registry
    assert actions.governance is registry_governance
    assert actions.handlers == HANDLERS
    with pytest.raises(TypeError):
        actions.handlers["extra"] = AsyncMock()


@pytest.mark.parametrize("state", [SUCCEEDED, FAILED])
async def test_host_action_receives_the_run_and_returns_its_actual_outcome(monkeypatch, state):
    runtime = get_platform_runtime()
    outcome = ToolOutcome(state)
    handler = AsyncMock(return_value=outcome)
    actions = replace(runtime.workflow_actions, handlers={"example": handler})
    monkeypatch.setattr(runtime, "workflow_actions", actions)
    db, run, params = object(), object(), {"value": 1}
    assert await _typed(db, run, "example", params) == (outcome, state)
    handler.assert_awaited_once_with(db, run, params)


async def test_host_dispatch_preserves_context_and_refusal(monkeypatch):
    runtime = get_platform_runtime()
    tools = AsyncMock()
    tools.execute_tool_with_plugins.return_value = {"status": "refused", "error": "blocked"}
    monkeypatch.setattr(runtime, "workflow_actions", replace(runtime.workflow_actions, tools=tools))
    context = object()
    result = await dispatch_prepared("example", {}, context)
    assert result.state == FAILED
    tools.execute_tool_with_plugins.assert_awaited_once_with("example", {}, context)
