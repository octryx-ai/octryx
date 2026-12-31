"""The seed roles that may use the built-in internal writes, and the seed upgrade of a catalog from before those grants:
only a provably unchanged standard role gains them."""
from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from app.models.runtime.work_role_model import (
    WorkRole,
    WorkRoleFunction,
    WorkRoleFunctionLink,
    WorkspaceWorkRoleSettings,
)
from app.services.work_role_model.effective import effective_permission
from app.services.work_role_model.grant_checks import tool_refusal
from app.services.work_role_model.seeds import SEED_ROLES, ensure_seed_catalog
from app.tool_contracts.context import ToolContext
from app.tool_contracts.write_risk import WRITE_RISK_DEFINITION_NAMES
from app.tools.registry import execute_tool
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.work_role_support import assign_seed_role

DEVELOPER_TOOLS = frozenset({
    "build_engineering_knowledge_pack", "pack_draft_add_item", "pack_draft_create", "pack_draft_finalize",
    "snapshot_create", "worktree_create"})
ADMIN_TOOLS = DEVELOPER_TOOLS | {"run_design_trace_sync_workflow"}
EXPECTED = {"engineer": DEVELOPER_TOOLS, "workspace_admin": ADMIN_TOOLS}
NEW_FUNCTIONS = frozenset({"code_checkpoints", "knowledge_pack_drafts", "design_trace_sync"})


async def _role(db, key: str) -> WorkRole:
    return (await db.execute(select(WorkRole).where(WorkRole.key == key, WorkRole.project_id.is_(None)))).scalar_one()


async def _function(db, key: str) -> WorkRoleFunction:
    return (await db.execute(select(WorkRoleFunction).where(
        WorkRoleFunction.key == key, WorkRoleFunction.project_id.is_(None)))).scalar_one()


async def _links(db) -> dict[str, frozenset[str]]:
    found: dict[str, set[str]] = {}
    rows = await db.execute(select(WorkRole.key, WorkRoleFunction.key).join(
        WorkRoleFunctionLink, WorkRoleFunctionLink.role_id == WorkRole.id).join(
        WorkRoleFunction, WorkRoleFunction.id == WorkRoleFunctionLink.function_id))
    for role, function in rows.all():
        found.setdefault(role, set()).add(function)
    return {role: frozenset(keys) for role, keys in found.items()}


async def _entries(db) -> dict[str, frozenset[str]]:
    tools = dict((await db.execute(select(WorkRoleFunction.key, WorkRoleFunction.tools_json))).tuples().all())
    return {role: frozenset(entry for key in keys for entry in tools[key]) for role, keys in (await _links(db)).items()}


async def _earlier_catalog(db) -> dict[str, frozenset[str]]:
    # The catalog as the baseline migration seeds it: without the functions for the internal writes.
    await ensure_seed_catalog(db)
    ids = select(WorkRoleFunction.id).where(WorkRoleFunction.key.in_(NEW_FUNCTIONS))
    await db.execute(delete(WorkRoleFunctionLink).where(WorkRoleFunctionLink.function_id.in_(ids)))
    await db.execute(delete(WorkRoleFunction).where(WorkRoleFunction.key.in_(NEW_FUNCTIONS)))
    await db.flush()
    return await _links(db)


async def _grant(db, role_key: str):
    workspace = await seed_workspace(db)
    db.add(WorkspaceWorkRoleSettings(project_id=workspace, role_based_tools=True))
    member = await seed_member(db, workspace_id=workspace, role="member")
    await assign_seed_role(db, workspace, role_key, user_id=member)
    return await effective_permission(db, member, workspace)


@pytest.mark.asyncio
@pytest.mark.parametrize("role_key", sorted(seed.key for seed in SEED_ROLES))
async def test_a_seed_role_may_use_exactly_the_internal_writes_that_fit_its_task(db, role_key):
    grant = await _grant(db, role_key)
    allowed = {name for name in ADMIN_TOOLS if tool_refusal(grant, name) is None}
    assert allowed == EXPECTED.get(role_key, frozenset())


@pytest.mark.asyncio
async def test_the_grants_open_no_other_write(db):
    await _earlier_catalog(db)
    before = await _entries(db)
    await ensure_seed_catalog(db)
    after = await _entries(db)
    assert {key: after[key] - before[key] for key in after if after[key] != before[key]} == EXPECTED
    assert ADMIN_TOOLS <= WRITE_RISK_DEFINITION_NAMES


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", sorted(ADMIN_TOOLS))
async def test_a_granted_role_still_needs_the_change_capability(db, tool_name):
    grant = await _grant(db, "workspace_admin")
    state = {"class": "read_only", "enforced": True, "source": "test", "escalation_decision": None}
    context = ToolContext(user_id=grant.user_id, project_ids=[], roles=[], session_id="s1", project_config={},
                          run_capability=state, work_role_grant=grant)
    refusal = (await execute_tool(tool_name, {}, context))["capability_refusal"]
    assert (refusal["run_capability"], refusal["required_capability"]) == ("read_only", "change")


@pytest.mark.asyncio
async def test_an_unchanged_earlier_catalog_is_upgraded_once(db):
    earlier = await _earlier_catalog(db)
    await ensure_seed_catalog(db)
    upgraded = await _links(db)
    assert {key for key in earlier if upgraded[key] != earlier[key]} == set(EXPECTED)
    assert upgraded["engineer"] - earlier["engineer"] == {"code_checkpoints", "knowledge_pack_drafts"}
    assert upgraded["workspace_admin"] - earlier["workspace_admin"] == NEW_FUNCTIONS
    await ensure_seed_catalog(db)
    assert await _links(db) == upgraded


ROLE_EDITS = {
    "version": {"version": 2},
    "name": {"name": "Coder"},
    "description": {"description": "Ours"},
    "inactive": {"is_active": False},
    "trusted": {"trusted": True},
    "delivery": {"delivery_connections": "selected"},
    "connections": {"connection_ids_json": ["conn-1"]},
    "commands": {"command_policy_json": {"allow": [], "deny": ["rm *"]}},
    "not built in": {"built_in": False},
}


@pytest.mark.asyncio
@pytest.mark.parametrize("edit", ROLE_EDITS.values(), ids=ROLE_EDITS.keys())
async def test_an_adapted_role_is_never_extended(db, edit):
    earlier = await _earlier_catalog(db)
    role = await _role(db, "engineer")
    for field, value in edit.items():
        setattr(role, field, value)
    await db.flush()
    await ensure_seed_catalog(db)
    links = await _links(db)
    assert links["engineer"] == earlier["engineer"]
    assert NEW_FUNCTIONS <= links["workspace_admin"], "the untouched role is still upgraded"


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["removed", "added"])
async def test_a_role_with_other_functions_is_never_extended(db, change):
    await _earlier_catalog(db)
    role = await _role(db, "engineer")
    if change == "removed":
        delivery = await _function(db, "delivery")
        await db.execute(delete(WorkRoleFunctionLink).where(
            WorkRoleFunctionLink.role_id == role.id, WorkRoleFunctionLink.function_id == delivery.id))
    else:
        db.add(WorkRoleFunctionLink(role_id=role.id, function_id=(await _function(db, "decide_as_po")).id))
    await db.flush()
    before = (await _links(db))["engineer"]
    await ensure_seed_catalog(db)
    assert (await _links(db))["engineer"] == before


@pytest.mark.asyncio
async def test_a_role_whose_function_was_adapted_is_never_extended(db):
    earlier = await _earlier_catalog(db)
    delivery = await _function(db, "delivery")
    delivery.tools_json, delivery.tools_version = ["create_jira_ticket"], 2
    await db.flush()
    await ensure_seed_catalog(db)
    assert {key: (await _links(db))[key] for key in EXPECTED} == {key: earlier[key] for key in EXPECTED}
    assert (await _function(db, "delivery")).tools_json == ["create_jira_ticket"]


@pytest.mark.asyncio
async def test_a_grant_an_admin_took_away_does_not_come_back(db):
    await ensure_seed_catalog(db)
    role = await _role(db, "engineer")
    ids = select(WorkRoleFunction.id).where(WorkRoleFunction.key.in_(NEW_FUNCTIONS))
    await db.execute(delete(WorkRoleFunctionLink).where(
        WorkRoleFunctionLink.role_id == role.id, WorkRoleFunctionLink.function_id.in_(ids)))
    role.version += 1  # what every admin edit does
    await db.flush()
    await ensure_seed_catalog(db)
    assert not NEW_FUNCTIONS & (await _links(db))["engineer"]


@pytest.mark.asyncio
async def test_an_admins_own_function_with_a_new_key_is_neither_changed_nor_granted(db):
    await _earlier_catalog(db)
    db.add(WorkRoleFunction(key="code_checkpoints", name="Ours", description="", tools_json=["risk:admin"]))
    await db.flush()
    await ensure_seed_catalog(db)
    links = await _links(db)
    assert all("code_checkpoints" not in links[key] for key in EXPECTED)
    assert "knowledge_pack_drafts" in links["engineer"]
    assert (await _function(db, "code_checkpoints")).tools_json == ["risk:admin"]
