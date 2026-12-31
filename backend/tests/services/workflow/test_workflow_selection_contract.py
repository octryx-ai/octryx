"""The selection read contract: every resolution routing writes reads as one closed state."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.admin.admin_panel import ChatSendRequest
from app.schemas.operations.session import MessageCreate
from app.services.platform_agent_contracts.ceilings import ceiling_covers, class_rank
from app.services.run_admission.phased_catalog import highest_class
from app.services.workflow_contracts.registry import build_task_workflow_contract
from app.services.workflow_contracts.selected_contract import build_selected_workflow_contract
from app.services.workflow_routing import platform_selection
from app.services.workflow_routing.explicit_selection import resolve_workflow_selection_for_turn
from app.services.workflow_selection import selection

CODING = "coding_change_tdd"
RESOLUTIONS: tuple[tuple[Any, str, str], ...] = (
    (None, "none", "no_routing_resolution"),
    ({}, "none", "no_routing_resolution"),
    ({"status": "project_inactive"}, "project_inactive", "project_inactive"),
    ({"source": "explicit_workflow_key", "status": "unknown_key", "workflow_key": "gone"},
     "unknown_key", "unknown_workflow_key"),
    ({"source": "workflow_proposal", "status": "needs_confirmation"},
     "needs_confirmation", "proposal_needs_confirmation"),
    (platform_selection.platform_workflow_selection_resolution(platform_selection.SECURE_WORK_CODING_EXECUTION),
     "selected", "platform_service"),
    ({"source": "db", "status": "matched", "selection_source": "workflow_run",
      "workflow_contract": {"workflow_id": CODING}}, "selected", "workflow_run"),
    ({"source": "db", "status": "matched", "selection_source": "workflow_run"}, "none", "no_workflow_selected"),
    ({"source": "db", "status": "matched", "workflow_id": CODING}, "none", "no_workflow_selected"),
    ({"workflow_proposal": {"reason_code": "user_selected_no_workflow"}}, "none", "user_selected_no_workflow"),
    ({"workflow_proposal": {"status": "disabled"}}, "none", "proposal_disabled"),
    ({"workflow_proposal": {"status": "none"}}, "none", "proposal_none"),
)


@pytest.mark.parametrize(("resolution", "state", "reason"), RESOLUTIONS)
def test_a_resolution_reads_as_one_closed_state(resolution, state, reason):
    found = selection.workflow_selection_from_resolution(resolution)
    selected = state == "selected"
    assert found.selected is selected
    assert found.to_metadata() == {
        "version": "workflow_selection.v1", "state": state, "reason_code": reason,
        "workflow_id": CODING if selected else None,
        "workflow_key": "gone" if state == "unknown_key" else None,
    }
    assert state in selection.SELECTION_STATES and reason in selection.SELECTION_REASON_CODES


@pytest.mark.parametrize(("resolution", "state", "reason"), RESOLUTIONS)
def test_the_analysis_carries_a_contract_only_for_a_selected_workflow(resolution, state, reason):
    given = {"workflow_contract": {"workflow_id": "stale"}, "topic": "x"}
    decisions = {"capability_escalation": "allow_changes"}
    analysis = selection.selected_workflow_analysis(given, resolution, workflow_decisions=decisions)
    contract = analysis.pop("workflow_contract", None)
    assert (contract or {}).get("workflow_id") == (CODING if state == "selected" else None)
    routed = {"workflow_routing_policy_resolution": resolution} if resolution else {}
    assert analysis == {"topic": "x", "workflow_decisions": decisions, **routed}
    assert given == {"workflow_contract": {"workflow_id": "stale"}, "topic": "x"}


@pytest.mark.asyncio
async def test_what_routing_writes_for_a_turn_is_what_the_contract_reads(db):
    async def read(**turn: str) -> tuple[str, str, str]:
        resolution = await resolve_workflow_selection_for_turn(db, user_message="Fix the parser", **turn)
        found = selection.workflow_selection_from_resolution(resolution)
        return found.state, found.reason_code, found.workflow_key or found.workflow_id

    assert await read() == ("none", "no_workflow_selected", "")
    assert await read(workflow_key="none") == ("none", "user_selected_no_workflow", "")
    assert await read(workflow_key="does-not-exist") == ("unknown_key", "unknown_workflow_key", "does-not-exist")
    assert await read(workflow_key="incident-analysis") == ("needs_confirmation", "proposal_needs_confirmation", "")
    service = platform_selection.SECURE_WORK_CODING_EXECUTION
    assert await read(platform_workflow_service=service) == ("selected", "platform_service", CODING)


def test_a_contract_is_built_only_for_a_selected_workflow():
    selected = platform_selection.platform_workflow_selection_resolution(
        platform_selection.SECURE_WORK_CODING_EXECUTION)
    contract = build_selected_workflow_contract("Fix the parser", request_analysis={}, routing_resolution=selected)
    assert contract["workflow_id"] == CODING
    waiting = {"source": "workflow_proposal", "status": "needs_confirmation", "workflow_id": CODING}
    assert build_selected_workflow_contract("Fix the parser", request_analysis={}, routing_resolution=waiting) == {}
    assert build_task_workflow_contract("Fix the parser", request_analysis=None) == {}


@pytest.mark.parametrize("build", [lambda value: MessageCreate(content="x", workflow_decisions=value),
                                   lambda value: ChatSendRequest(prompt="x", workflow_decisions=value)])
def test_both_message_schemas_accept_closed_decisions_only(build):
    accepted = {"capability_escalation": "allow_changes"}
    assert build(accepted).workflow_decisions == accepted
    for refused in ({"unknown": "allow_changes"}, {"capability_escalation": "deliver"}):
        with pytest.raises(ValidationError, match="workflow decision"):
            build(refused)


def test_the_highest_phase_class_follows_the_ceiling_order():
    def phase(value: str) -> dict[str, Any]:
        return {"type": "phase", "config": {"workflow_contract": {"capability_class": value}}}

    assert highest_class({"nodes": [phase("change"), phase("deliver"), phase("read_only")]}) == "deliver"
    assert highest_class({"nodes": [phase("change"), phase("unknown")]}) == "change"
    assert highest_class({}) == "read_only"
    assert class_rank("unknown") == class_rank(None) == 0
    assert ceiling_covers("deliver", "change") and not ceiling_covers("change", "deliver")
