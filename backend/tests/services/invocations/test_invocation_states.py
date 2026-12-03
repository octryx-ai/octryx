from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.workspace_integrations.invocations.states import _task_state, _workflow_state


@pytest.mark.parametrize(("status", "waiting", "expected"), [
    ("running", None, "running"),
    ("waiting", "awaiting_approval", "needs_approval"),
    ("waiting", "awaiting_tool_approval", "needs_approval"),
    ("waiting", "watching", "running"),
    ("paused", None, "needs_configuration"),
    ("completed", None, "succeeded"),
    ("failed", None, "failed"),
    ("stopped", None, "failed"),
])
def test_a_workflow_run_maps_to_an_explicit_state(status, waiting, expected):
    run = SimpleNamespace(status=status, waiting_kind=waiting, last_error=None, pause_reason=None)
    assert _workflow_state(run)[0] == expected


@pytest.mark.parametrize(("status", "expected"), [
    ("pending", "queued"), ("queued", "queued"), ("running", "running"), ("success", "succeeded"),
    ("error", "failed"), ("cancelled", "failed"),
])
def test_an_action_run_maps_to_an_explicit_state(status, expected):
    assert _task_state(SimpleNamespace(status=status, error=None))[0] == expected
