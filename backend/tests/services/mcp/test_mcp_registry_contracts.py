"""The registry and capability contracts other modules call: ownership, audit, the governed Workspace and approvals."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import ComplianceAuditRecord, McpServerRegistration, Project
from app.services.mcp_audit_vocabulary import ACTION_CONFIGURATION_UPDATED
from app.services.mcp_capability_decisions import McpCapabilityDecision, decide_mcp_capability
from app.services.mcp_capability_gate import (
    McpCapabilityRef,
    governed_capability_workspace,
    mcp_capability_approval_subject,
)
from app.services.mcp_capability_listing import governed_mcp_capability_listing
from app.services.mcp_governance.capability_policy import McpCapabilityIndex, MirroredMcpCapability
from app.services.mcp_server_registry import (
    RegistrationChange,
    audit_registration_change,
    resolve_registration_owner,
)
from app.services.mcp_server_registry_writes import create_remote_mcp_server
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, tool_context
from tests.services.mcp.mcp_server_registry_support import _workspace

CAPABILITY = MirroredMcpCapability(
    server_name="docs", tool_name="write", binding_key="k", binding_status="active", is_enabled=True,
    capability_type_active=True, risk="write", scopes=(), schema_digest="d")


def _decide(capability: MirroredMcpCapability) -> McpCapabilityDecision:
    index = McpCapabilityIndex(workspace_id="ws", capabilities={("docs", "write"): capability})
    return decide_mcp_capability(index, server_name="docs", tool_name="write")


@pytest.mark.asyncio
async def test_a_registration_owner_is_the_platform_or_one_active_workspace(db):
    workspace = await _workspace(db)
    owner = await resolve_registration_owner(db, owner_scope=" Workspace ", workspace_id=workspace.id)
    assert (owner.scope, owner.workspace_id) == ("workspace", workspace.id)
    platform = await resolve_registration_owner(db, owner_scope="platform", workspace_id=None)
    assert (platform.scope, platform.workspace_id) == ("platform", None)

    inactive = Project(name=f"{workspace.name}-off", config={}, is_active=False)
    db.add(inactive)
    await db.flush()
    refused = (("workspace", None, 400), ("platform", workspace.id, 400), ("tenant", workspace.id, 400),
               ("workspace", "unknown", 404), ("workspace", inactive.id, 404))
    for scope, workspace_id, status in refused:
        with pytest.raises(HTTPException) as error:
            await resolve_registration_owner(db, owner_scope=scope, workspace_id=workspace_id)
        assert error.value.status_code == status, (scope, workspace_id)


@pytest.mark.asyncio
async def test_a_refused_owner_registers_no_server(db):
    body = {"name": "refused-docs", "owner_scope": "workspace", "workspace_id": "unknown",
            "url": "https://mcp.example.com/mcp"}
    with pytest.raises(HTTPException) as refused:
        await create_remote_mcp_server(db, body=body, actor_user_id=None)
    assert refused.value.status_code == 404
    rows = await db.execute(select(McpServerRegistration).where(McpServerRegistration.name == "refused-docs"))
    assert rows.scalars().all() == []


@pytest.mark.asyncio
async def test_a_registration_change_is_audited_in_the_registrations_own_workspace(db):
    workspace = await _workspace(db)
    registration = await create_remote_mcp_server(
        db, body={"name": "docs", "owner_scope": "workspace", "workspace_id": workspace.id,
                  "url": "https://mcp.example.com/mcp"}, actor_user_id=None)
    await audit_registration_change(db, registration, RegistrationChange(ACTION_CONFIGURATION_UPDATED),
                                    actor_user_id=None)
    await db.flush()
    rows = (await db.execute(select(ComplianceAuditRecord).where(
        ComplianceAuditRecord.resource_id == registration.id))).scalars().all()
    [row] = [row for row in rows if row.details["action"] == ACTION_CONFIGURATION_UPDATED]
    assert (row.project_id, row.outcome) == (workspace.id, "allowed")


@pytest.mark.asyncio
async def test_a_plugin_upgrade_audits_the_moved_server_and_an_unchanged_one_stays_silent(db):
    from app.services.plugins.upgrade_objects import _mcp

    workspace = await _workspace(db)
    user = await fetch_user(db, await seed_member(db, workspace_id=workspace.id))
    registration = await create_remote_mcp_server(
        db, body={"name": "plugin-docs", "owner_scope": "workspace", "workspace_id": workspace.id,
                  "url": "https://mcp.example.com/v1"}, actor_user_id=user.id)
    server = SimpleNamespace(name="plugin-docs", url="https://mcp.example.com/v2", transport=registration.transport,
                             description="")
    for _ in range(2):  # the second upgrade changes nothing
        await _mcp(db, server, {"id": registration.id}, user=user, workspace_id=workspace.id)
    await db.flush()
    rows = (await db.execute(select(ComplianceAuditRecord).where(
        ComplianceAuditRecord.resource_id == registration.id))).scalars().all()
    [row] = [row for row in rows if row.details["action"] == ACTION_CONFIGURATION_UPDATED]
    assert (row.project_id, row.actor_user_id) == (workspace.id, user.id)


def test_a_hidden_binding_denies_even_when_enabled():
    assert _decide(CAPABILITY).allowed is True
    hidden = replace(CAPABILITY, binding_status="hidden")
    assert hidden.is_hidden and not CAPABILITY.is_hidden
    decision = _decide(hidden)
    assert (decision.allowed, decision.matched_rule) == (False, "binding_status_hidden")


@pytest.mark.asyncio
async def test_only_one_server_owned_workspace_governs_a_capability(db):
    context = tool_context(user_id="u", project_id="ws", project_ids=["other"], db=db)
    assert governed_capability_workspace(context, server_name="docs", tool_name="write") == "ws"

    refused = (
        (tool_context(user_id="u", project_id=None, project_ids=[], db=db), "missing_workspace_context"),
        (tool_context(user_id="u", project_id=None, project_ids=["a", "b"], db=db), "ambiguous_workspace_context"),
        (tool_context(user_id="u", project_id="ws", project_ids=[], db=None), "missing_workspace_context"),
    )
    for ungoverned, reason in refused:
        decision = governed_capability_workspace(ungoverned, server_name="docs", tool_name="write")
        assert isinstance(decision, McpCapabilityDecision)
        assert (decision.allowed, decision.reason) == (False, reason)
        listing = await governed_mcp_capability_listing(
            ungoverned, server_name="docs", tools=[SimpleNamespace(name="write")])
        assert listing.visible == () and listing.blocked_result["reason"] == reason


def test_the_approval_subject_carries_the_decided_risk_and_the_calls_arguments():
    ref = McpCapabilityRef(server_name="Docs", tool_name="write", arguments={"path": "a"})
    subject = mcp_capability_approval_subject(ref, _decide(CAPABILITY))
    assert (subject.subject_key, subject.risk, subject.payload) == ("mcp__docs__write", "write", {"path": "a"})
