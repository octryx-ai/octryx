"""Neighbours over MCP and in the Web preview: active rows only, the reader's sources only, both before the limit."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import User
from app.models.project.knowledge_source_acl import KnowledgeSourceAcl, KnowledgeSourceAclPrincipal
from app.models.security.user import UserProject
from app.services.auth import create_access_token
from app.services.knowledge.access.acl_keys import principal_key_for_email
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.access.linked_rows import LinkedRowReader
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge_graph import get_neighbors, search_graph_nodes, upsert_edge, upsert_node
from app.services.knowledge_graph.identity import merge_nodes
from app.services.knowledge_retrieval.entity_lookup import entity_tool_handlers
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider, seed_workspace
from tests.policy_engine_support import grant_role

pytestmark = pytest.mark.asyncio

PREVIEW = "/admin/chat/api/panel/knowledge/retrieval-preview"
SOURCE_KEY = "handbook.failover"


async def _node(db, project, name, *refs):
    return await upsert_node(
        db, project_id=project, node_type="module", node_key=name, display_name=name, description=f"About {name}",
        source_refs=list(refs), embed=False, resolve_by_alias=False,
    )


async def _edge(db, project, source, target, *refs):
    return await upsert_edge(
        db, project_id=project, edge_type="uses", source_node_id=source.id, target_node_id=target.id,
        description=f"{source.display_name} uses {target.display_name}", source_refs=list(refs), embed=False,
    )


async def _member(db, project, role="member"):
    return await db.get(User, await seed_member(db, workspace_id=project, role=role))


async def _restricted_source(db, project, *readers):
    owner = await _member(db, project, "admin")
    runtime, _, _ = build_runtime()
    revision = await ingest_text_source(
        db, runtime=runtime, authorized=await authorize_workspace(db, current_user=owner, workspace_id=project),
        source_key=SOURCE_KEY, display_title="Handbook", declared_media_type="text/markdown",
        data=b"The failover handbook.\n", created_by=owner.id,
    )
    while await EvidenceProjector(runtime).project_once(db, worker_id="neighbor-visibility") is not None:
        pass
    db.add(KnowledgeSourceAcl(project_id=project, source_key=SOURCE_KEY, restriction="restricted"))
    for reader in readers:
        db.add(KnowledgeSourceAclPrincipal(
            project_id=project, source_key=SOURCE_KEY, principal_key=principal_key_for_email(reader.email)
        ))
    await db.flush()
    return derive_evidence_key(revision.revision_id, 1)


async def _mcp(db, user, node, **arguments):
    neighbors = entity_tool_handlers(LinkedRowReader)["entity_neighbors"]
    return await neighbors(db, user=user, arguments={"node": node, **arguments})


def _names(result):
    assert result["relation_count"] == len(result["relations"])
    return [relation["neighbor"]["display_name"] for relation in result["relations"]]


async def _previewed(db, user, project, name):
    found = await search_graph_nodes(
        db, query=name, project_ids=[project], limit=1, with_neighbors=True,
        visible=LinkedRowReader(db, user, [project]),
    )
    return [entry["node"]["display_name"] for entry in found[0]["neighbors"]]


async def _hub_with_inactive_rows(db, project):
    hub = await _node(db, project, "hub")
    for index in range(12):
        (await _edge(db, project, hub, await _node(db, project, f"old-relation-{index}"))).status = "superseded"
        retired = await _node(db, project, f"old-node-{index}")
        await _edge(db, project, retired, hub)
        retired.status = "merged"
    for name in ("live-a", "live-b"):
        await _edge(db, project, hub, await _node(db, project, name))
    await db.flush()
    return hub


async def test_inactive_edges_and_nodes_are_neither_shown_nor_counted(db):
    project = await seed_workspace(db)
    user = await _member(db, project)
    hub = await _hub_with_inactive_rows(db, project)
    assert _names(await _mcp(db, user, hub.id)) == ["live-a", "live-b"]
    assert await _previewed(db, user, project, "hub") == ["live-a", "live-b"]
    assert [entry["node"]["display_name"] for entry in await get_neighbors(db, node_id=hub.id)] == ["live-a", "live-b"]


async def test_inactive_rows_do_not_use_up_the_limit(db):
    project = await seed_workspace(db)
    user = await _member(db, project)
    hub = await _hub_with_inactive_rows(db, project)
    visible = LinkedRowReader(db, user, [project])
    for reader in (None, visible):
        limited = await get_neighbors(db, node_id=hub.id, limit=1, visible=reader)
        assert [entry["node"]["display_name"] for entry in limited] == ["live-a"]
    assert _names(await _mcp(db, user, hub.id, limit=1)) == ["live-a"]


async def test_an_inactive_entity_is_not_found_and_does_not_shadow_an_active_one(db):
    project, other = await seed_workspace(db), await seed_workspace(db)
    user = await _member(db, project)
    db.add(UserProject(user_id=user.id, project_id=other, role="member"))
    retired, active = await _node(db, project, "gateway"), await _node(db, other, "gateway")
    retired.status = "retired"
    await db.flush()
    assert await _mcp(db, user, retired.id) == {"error": f"Entity not found: {retired.id}"}
    assert (await _mcp(db, user, "gateway"))["entity"]["id"] == active.id


async def test_the_name_of_a_merged_entity_leads_to_the_kept_one(db):
    project = await seed_workspace(db)
    user = await _member(db, project)
    keep, merged = await _node(db, project, "orders"), await _node(db, project, "orders-old")
    await _edge(db, project, merged, await _node(db, project, "checkout"))
    await merge_nodes(db, keep_node_id=keep.id, merge_node_id=merged.id)
    result = await _mcp(db, user, "orders-old")
    assert result["entity"]["id"] == keep.id and _names(result) == ["checkout"]


@pytest.mark.parametrize("role", ["viewer", "member", "admin"])
async def test_every_workspace_role_needs_the_source_permission(db, role):
    project = await seed_workspace(db)
    denied, admitted = await _member(db, project, role), await _member(db, project, role)
    key = await _restricted_source(db, project, admitted)
    hub = await _node(db, project, "hub")
    for index in range(12):
        await _edge(db, project, hub, await _node(db, project, f"linked-node-{index}", key))
        await _edge(db, project, hub, await _node(db, project, f"linked-edge-{index}"), key)
    await _edge(db, project, hub, await _node(db, project, "open"))

    assert _names(await _mcp(db, denied, hub.id, limit=1)) == ["open"]
    assert await _previewed(db, denied, project, "hub") == ["open"]
    assert len(_names(await _mcp(db, admitted, hub.id))) == 25
    assert _names(await _mcp(db, admitted, hub.id, limit=10)) == await _previewed(db, admitted, project, "hub")


async def test_a_platform_role_opens_no_foreign_workspace(db):
    project = await seed_workspace(db)
    hub, shared = await _node(db, project, "hub"), await _node(db, None, "shared")
    await _edge(db, project, hub, shared)
    outsider = await db.get(User, await seed_outsider(db))
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    for user in (outsider, admin):
        for name in (hub.id, "hub"):
            assert await _mcp(db, user, name) == {"error": f"Entity not found: {name}"}
        assert _names(await _mcp(db, user, shared.id)) == []


@pytest.mark.parametrize("role", ["viewer", "member"])
async def test_the_preview_refuses_a_non_admin(client, db, role):
    project = await seed_workspace(db)
    user = await _member(db, project, role)
    await grant_role(db, user.id, role)
    response = await client.post(
        PREVIEW, json={"query": "hub", "project_id": project},
        headers={"Authorization": f"Bearer {create_access_token(user.id)}"},
    )
    assert response.status_code == 403


async def test_relation_search_discards_retired_endpoints_before_ranking(db, monkeypatch):
    from app.services.knowledge_graph import retrieval

    async def keyword_only(*args):
        return None

    monkeypatch.setattr(retrieval, "_query_embedding", keyword_only)
    project = await seed_workspace(db)
    await _hub_with_inactive_rows(db, project)
    results = await retrieval.search_graph_edges(db, query="hub", project_ids=[project])
    assert {row["description"] for row in results} == {"hub uses live-a", "hub uses live-b"}
