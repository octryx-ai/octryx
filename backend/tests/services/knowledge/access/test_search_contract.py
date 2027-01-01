"""The two agent tools must use the same citable source revisions and binding checks."""

import pytest

from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.tools.knowledge_evidence.search import KnowledgeSearchTool
from app.tools.knowledge_impl._knowledge_retrieve import KnowledgeRetrieveTool
from tests.knowledge_evidence_seed_support import seed_outsider, tool_context
from tests.services.knowledge.access.test_knowledge_workspace_bindings import (
    QUERY,
    _world,
    create_binding,
    revoke_binding,
)


@pytest.mark.parametrize("mode", ["naive", "mix", "local", "global"])
async def test_every_view_rechecks_bindings_and_source_acl(db, mode):
    _, user, authorized, project, library, _ = await _world(db)
    binding = await create_binding(
        db, reader=authorized[project], source_workspace_id=library, products=[], reason="", user=user
    )
    context = tool_context(user_id=user.id, project_id=project, project_ids=[project], db=db)
    params = {"query": QUERY, "mode": mode}
    for expected in (3, 1, 0):
        current = await KnowledgeSearchTool().execute({"query": QUERY}, context)
        adapted = await KnowledgeRetrieveTool().execute(params, context)
        assert len(current["evidence"]) == expected
        assert adapted["evidence"] == current["evidence"]
        assert adapted["mode"] == mode
        assert len(adapted["chunks"]) == (expected if mode in ("mix", "naive") else 0)
        if expected == 3:
            await revoke_binding(db, workspace=authorized[library], binding_id=binding.id, user=user)
        elif expected == 1:
            db.add(KnowledgeSourceAcl(project_id=project, source_key="runbook", restriction="restricted"))
            await db.commit()
        else:
            assert not adapted["context"]
            assert not any(adapted["counts"].values())


async def test_stale_turn_membership_cannot_read_another_users_workspace(db):
    _, _, _, project, _, _ = await _world(db)
    context = tool_context(user_id=await seed_outsider(db), project_id=project, project_ids=[project], db=db)
    params = {"query": QUERY}
    assert await KnowledgeRetrieveTool().execute(params, context) == await KnowledgeSearchTool().execute(params, context)


async def test_inactive_workspace_denies_both_tools(db):
    from app.models import Project

    _, user, _, project, _, _ = await _world(db)
    context = tool_context(user_id=user.id, project_id=project, project_ids=[project], db=db)
    workspace = await db.get(Project, project)
    workspace.is_active = False
    await db.commit()
    for tool in (KnowledgeSearchTool(), KnowledgeRetrieveTool()):
        result = await tool.execute({"query": QUERY}, context)
        assert "error" in result and not result.get("evidence")


async def test_inactive_bound_workspace_is_excluded_without_hiding_primary_results(db):
    from app.models import Project

    _, user, authorized, project, library, _ = await _world(db)
    await create_binding(db, reader=authorized[project], source_workspace_id=library, products=[], reason="", user=user)
    context = tool_context(user_id=user.id, project_id=project, project_ids=[project], db=db)
    workspace = await db.get(Project, library)
    workspace.is_active = False
    await db.commit()
    for tool in (KnowledgeSearchTool(), KnowledgeRetrieveTool()):
        result = await tool.execute({"query": QUERY}, context)
        assert len(result["evidence"]) == 1
