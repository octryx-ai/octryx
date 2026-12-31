"""A Workspace-bound MCP grant reaches packs like a Workspace-bound key, over the native protocol: no draft of unknown
origin and no platform admin right. An unbound launcher grant keeps both."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import EngineeringKnowledgePackItem, EngineeringKnowledgePackVersion, Role, UserRole
from app.services.agent_gateway.capability import PLATFORM_MCP_TOOL_PREFIX, enforce_capability
from app.services.approval_resolution.resolution_service import resolve_approval_request
from app.tools.registry import execute_tool
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.mcp_claude_code_parity_support import SCOPES, _caller, _gateway_session, _native
from tests.mcp_native_support import mcp_request, native_token
from tests.tools.misc.engineering_knowledge_pack_evidence_support import cited_item, workspace_context
from tests.tools.misc.engineering_knowledge_search_tools_support import _create_java_draft, _create_person

pytestmark = pytest.mark.asyncio
JAVA = {"pack_name": "Java Spring migration pack", "stack_key": "java-spring",
        "source_versions": {"java": "21", "spring_boot": "3.4"},
        "target_versions": {"java": "25", "spring_boot": "4.0.3"}}
BOUND = pytest.mark.parametrize("bound", ["one", "several"])


async def _world(db, monkeypatch, *, bound: str | None, admin: bool = False) -> SimpleNamespace:
    _native(db, monkeypatch)
    workspace, second = await seed_workspace(db), await seed_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role="member")
    if admin:
        role_id = await db.scalar(select(Role.id).where(Role.name == "admin"))
        db.add(UserRole(user_id=member, role_id=role_id))
    key = str(uuid.uuid4())
    gateway = await _gateway_session(db, member, workspace, key)
    await db.commit()
    hook = {"tool_name": PLATFORM_MCP_TOOL_PREFIX + "pack_draft_create", "tool_input": {}, "cwd": "/work/pay",
            "permission_mode": "default"}
    assert await enforce_capability(db, session=gateway, session_key=key, hook_input=hook) is None
    await db.commit()
    grant = {None: None, "one": [workspace], "several": [second, workspace]}[bound]
    token = await native_token(db, user_id=member, scopes=list(SCOPES), project_ids=grant)
    return SimpleNamespace(db=db, workspace=workspace, member=member, grant=grant, token=token,
                           headers={"X-Octryx-Workspace": workspace, "X-Octryx-Session": key})


async def _call(world, name: str, arguments: dict) -> dict:
    answer = await mcp_request(world.token, "tools/call", {"name": name, "arguments": arguments}, world.headers)
    return json.loads(answer["result"]["content"][0]["text"])


async def _approved(world, name: str, arguments: dict) -> dict:
    held = await _call(world, name, arguments)
    assert held.get("approval_required") is True, held
    await resolve_approval_request(
        world.db, approval_id=held["approval_id"], resolved_by=world.member, status="approved")
    await world.db.commit()
    return await _call(world, name, arguments)


async def _seen(world, version_id: str) -> bool:
    read = await _call(world, "engineering_pack_get", {"pack_version_id": version_id})
    found = await _call(world, "engineering_pack_search", {"status": "all", "quality_status": "all"})
    listed = version_id in {pack["pack_version_id"] for pack in found["packs"]}
    assert listed is ("pack" in read), (read, found)
    return listed


async def _items(db, version_id: str) -> int:
    return await db.scalar(select(func.count(EngineeringKnowledgePackItem.id)).where(
        EngineeringKnowledgePackItem.pack_version_id == version_id))


@BOUND
@pytest.mark.parametrize("admin", [False, True], ids=["owner", "platform-admin"])
async def test_a_bound_grant_reaches_no_draft_outside_its_workspaces(db, monkeypatch, bound, admin):
    world = await _world(db, monkeypatch, bound=bound, admin=admin)
    # The member's own older draft, and for the admin the draft of somebody else.
    draft = await _create_java_draft(db, owner_id=await _create_person(db) if admin else world.member)
    before = await _items(db, draft.id)

    assert not await _seen(world, draft.id)
    added = await _approved(world, "pack_draft_add_item", cited_item({"pack_version_id": draft.id}))
    submitted = await _approved(world, "pack_draft_finalize", {"pack_version_id": draft.id})

    assert added["reason"] == submitted["reason"] == "pack_version_not_found"
    await db.refresh(draft)
    assert (draft.status, draft.origin_workspace_id, await _items(db, draft.id)) == ("draft", None, before)


@BOUND
async def test_a_bound_admin_grant_adds_no_version_to_a_foreign_pack(db, monkeypatch, tmp_path, bound):
    world = await _world(db, monkeypatch, bound=bound, admin=True)
    draft = await _create_java_draft(db, owner_id=await _create_person(db))
    opened = await _approved(world, "pack_draft_create", JAVA)
    context = workspace_context(db, tmp_path, world.member, world.workspace)
    context.mcp_caller = _caller(world.member, world.workspace, bound_project_ids=tuple(world.grant))
    built = await execute_tool(
        "build_engineering_knowledge_pack", {**JAVA, "allow_network": False}, context)

    assert opened["reason"] == "pack_not_owned"
    assert [blocker["code"] for blocker in built["blockers"]] == ["pack_not_owned"], built
    assert await db.scalar(select(func.count(EngineeringKnowledgePackVersion.id)).where(
        EngineeringKnowledgePackVersion.pack_id == draft.pack_id)) == 1


@BOUND
async def test_a_bound_grant_drafts_and_reads_inside_its_workspace(db, monkeypatch, bound):
    world = await _world(db, monkeypatch, bound=bound)
    opened = await _approved(world, "pack_draft_create", JAVA)
    version = await db.get(EngineeringKnowledgePackVersion, opened["pack_version_id"])
    assert version.origin_workspace_id == world.workspace and await _seen(world, version.id)


@pytest.mark.parametrize("admin", [False, True], ids=["owner", "platform-admin"])
async def test_an_unbound_launcher_grant_keeps_older_drafts_and_the_admin_right(db, monkeypatch, admin):
    world = await _world(db, monkeypatch, bound=None, admin=admin)
    draft = await _create_java_draft(db, owner_id=await _create_person(db) if admin else world.member)
    assert await _seen(world, draft.id)
    added = await _approved(world, "pack_draft_add_item", cited_item({"pack_version_id": draft.id}))
    assert added.get("updated") is False, added
