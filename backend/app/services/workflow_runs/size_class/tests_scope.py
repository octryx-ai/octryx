"""What the agent's own test runs cover (``"agent_tests": "affected" | "full"``)."""

from __future__ import annotations

from typing import Any

from ....models import WorkflowRun
from . import class_config

AFFECTED, FULL = "affected", "full"


def agent_tests(run: WorkflowRun | None) -> str:
    return AFFECTED if class_config(run).get("agent_tests") == AFFECTED else FULL


def pipeline_later(graph: Any, node_id: str) -> bool:
    from ..pipeline import pipeline_reachable

    # A later pipeline covers the full suite even when an intervening gate judges the current phase.
    return pipeline_reachable(graph, node_id, cross_gates=True)


__all__ = ["AFFECTED", "FULL", "agent_tests", "pipeline_later"]
