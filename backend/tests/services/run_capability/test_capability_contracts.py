"""The contracts run capability decides with: run modes, platform agents, session decisions, marker lines."""

from __future__ import annotations

import pytest

from app.agent.mode_keys import normalize_agent_mode_key, normalize_capability_type
from app.agent.runtime_defaults import SYSTEM_AGENT_MODE_DEFINITIONS
from app.ai_marker_lines import with_markers, without_markers
from app.models import Session, User
from app.services.agent_mode import resolve_agent_mode
from app.services.command_analysis.contract import CAPABILITY_RULE_DETAIL_KEY
from app.services.platform_agent_contracts.identity import PLATFORM_AGENT_KEYS
from app.services.run_capability import resolve_run_capability
from app.services.run_capability.escalation import capability_refusal_for_command, record_capability_escalation
from app.services.run_capability.resolution import mode_capability_type
from app.services.security_analyzer import analyze_security_risk
from app.services.workflow_selection.decisions import (
    ALLOW_CHANGES,
    CAPABILITY_ESCALATION_DECISION,
    build_workflow_decision_request,
    record_workflow_decisions,
    recorded_workflow_decisions,
)
from app.tool_contracts.context import ToolContext


async def _resolve(db, *, definition=None, metadata=None, requested="", parent=None):
    return await resolve_run_capability(
        db, session_metadata=metadata or {}, routing_resolution={"source": "chat", "status": "none"},
        requested_agent_type=requested, agent_definition=definition, parent_session_id=parent)


@pytest.mark.asyncio
@pytest.mark.parametrize("key", [*(mode.key for mode in SYSTEM_AGENT_MODE_DEFINITIONS),
                                 " Coding ", "coding!", "no-such-mode", "---"])
async def test_a_mode_key_has_the_capability_the_agent_mode_service_resolves(key):
    assert mode_capability_type(key) == (await resolve_agent_mode(None, key)).capability_type


def test_no_mode_key_names_no_capability():
    assert mode_capability_type("") == mode_capability_type("  ") == ""
    assert normalize_agent_mode_key(None) == normalize_capability_type("unsupported") == "diagnosis"


@pytest.mark.asyncio
async def test_a_platform_agents_mode_never_decides_the_class():
    own = await _resolve(None, definition={"agent_type": "coding"})
    assert own.source == "agent_definition"

    for key in PLATFORM_AGENT_KEYS:
        platform = await _resolve(None, definition={"agent_type": "coding", "builtinKey": key})
        assert (platform.source, platform.capability_class) == ("chat_default", "read_only")


@pytest.mark.asyncio
async def test_a_child_run_never_exceeds_the_recorded_class_of_its_parent(db):
    from sqlalchemy import select

    user = (await db.execute(select(User))).scalars().first()
    db.add(Session(id="capability-parent", user_id=user.id, agent_type="chat", status="active", metadata_={
        "execution_profile": {"capability": {"class": "change", "enforced": True}}}))
    await db.flush()

    child = await _resolve(db, parent="capability-parent")

    assert (child.capability_class, child.source) == ("change", "sub_agent_parent")


@pytest.mark.asyncio
async def test_a_recorded_decision_is_reported_and_audited_but_raises_nothing():
    metadata: dict = {}
    record_workflow_decisions(metadata, {CAPABILITY_ESCALATION_DECISION: ALLOW_CHANGES})
    assert recorded_workflow_decisions(metadata) == {CAPABILITY_ESCALATION_DECISION: ALLOW_CHANGES}

    resolution = await _resolve(None, metadata=metadata)
    assert (resolution.escalation_decision, resolution.escalated) == (ALLOW_CHANGES, False)
    await record_capability_escalation(None, session_metadata=metadata, resolution=resolution, user_id=None,
                                       session_id=None)
    assert metadata["run_capability_escalation"]["decision"] == ALLOW_CHANGES
    assert build_workflow_decision_request("unknown", None) is None


@pytest.mark.asyncio
async def test_the_analyzers_capability_finding_becomes_a_capability_refusal(db):
    context = ToolContext(user_id="u-1", project_ids=[], roles=[], session_id="s-1", db=db,
                          project_config={"security_analyzer_chain": ["exec_policy"]},
                          run_capability={"class": "read_only", "enforced": True})

    report = await analyze_security_risk("run_command", "touch notes.txt", context)
    refusal = capability_refusal_for_command("run_command", report, context)

    assert [finding.details[CAPABILITY_RULE_DETAIL_KEY] for finding in report.findings] == ["read_only"]
    assert refusal["exec_policy_reason"] == report.reason
    assert refusal["capability_refusal"]["required_capability"] == "change"

    read = await analyze_security_risk("run_command", "cat notes.txt", context)
    assert read.action == "allow" and capability_refusal_for_command("run_command", read, context) is None


def test_marker_lines_leave_a_write_and_return_to_it():
    line = "— Written by an agent (model) — responsible: Anna."
    marked = {"comment": f"Done\n\n{line}", "ticket_id": "CHEF-1", "note": line}

    clean, lines = without_markers(marked)

    assert clean == {"comment": "Done", "ticket_id": "CHEF-1"} and lines == {"comment": line, "note": line}
    assert with_markers(clean, lines) == marked
