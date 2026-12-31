"""Read a persisted run target or scheduled action without starting the workflow engine."""

from __future__ import annotations

from typing import Any

from ...models import WorkflowRun

ACTION_CONFIG_KEY = "workflow_run"
CONTEXT_KEY = "runtime_target"
KIND_SERVER, KIND_DEVICE, KIND_TERMINAL = "server", "device", "terminal"
KINDS = (KIND_SERVER, KIND_DEVICE, KIND_TERMINAL)


def stored_target(run: WorkflowRun | None) -> dict[str, Any] | None:
    target = dict(run.context or {}).get(CONTEXT_KEY) if run is not None else None
    return dict(target) if isinstance(target, dict) and target.get("kind") in KINDS else None


def action_run_config(task: Any) -> dict[str, Any] | None:
    raw = dict(getattr(task, "config", None) or {}).get(ACTION_CONFIG_KEY)
    return dict(raw) if isinstance(raw, dict) and str(raw.get("workflow_key") or "").strip() else None
