"""From Correction to Check and the agent checks on pull requests, measured at the event (never from a database
query)."""

from __future__ import annotations

from .metric_types import Counter, _Metric

PROPOSALS = Counter("octryx_check_proposals_total", "Check proposals made (proposed) and decided (approved, rejected,"
                    " edited) by Workspace and check kind", ("workspace", "kind", "state"))

PROOFS = Counter("octryx_check_proposal_proofs_total", "Proofs of proposed checks offered to a device (offered) and"
                 " how they ended (proven, failed, unavailable) by Workspace", ("workspace", "outcome"))

AGENT_CHECKS = Counter("octryx_agent_check_results_total", "Agent check results posted on pull requests (pass, fail,"
                       " not_applicable, error) by Workspace and severity", ("workspace", "severity", "verdict"))

METRICS: tuple[_Metric, ...] = (PROPOSALS, PROOFS, AGENT_CHECKS)


def count(workspace_id: str, kind: str, state: str) -> None:
    PROPOSALS.inc(workspace=workspace_id, kind=kind or "unknown", state=state)


def count_proof(workspace_id: str, outcome: str) -> None:
    PROOFS.inc(workspace=workspace_id, outcome=outcome)


def count_agent_check(workspace_id: str, severity: str, verdict: str) -> None:
    AGENT_CHECKS.inc(workspace=workspace_id, severity=severity, verdict=verdict)


def reset() -> None:
    for metric in METRICS:
        metric.series.clear()
