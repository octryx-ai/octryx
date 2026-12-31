"""The Web retrieval preview and the MCP entity tools apply the shared source permissions to rows that link a
ledger source; rows of tickets and agent sessions stay under their Workspace alone."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import KnowledgeChunk, User
from app.models.project.knowledge_source_acl import KnowledgeSourceAcl, KnowledgeSourceAclPrincipal
from app.models.project.knowledge_source_sync import KnowledgeSourceConnector, KnowledgeSourceSyncItem
from app.models.security.user import UserProject
from app.services.knowledge.access.acl_keys import principal_key_for_email
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.access.bindings import create_binding, revoke_binding
from app.services.knowledge.access.linked_rows import LinkedRowReader
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge_graph import add_claim, upsert_edge, upsert_node
from app.services.knowledge_retrieval.entity_lookup import entity_tool_handlers
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import seed_workspace

pytestmark = pytest.mark.asyncio

ENTITY_TOOLS = entity_tool_handlers(LinkedRowReader)
mcp_entity_search, mcp_entity_neighbors = ENTITY_TOOLS["entity_search"], ENTITY_TOOLS["entity_neighbors"]

PREVIEW = "/admin/chat/api/panel/knowledge/retrieval-preview"
SOURCE_URL = "https://wiki.example.org/pages/42"
WORD = "zephyrine"
SECRET = f"{WORD} linkedsecret"
OPEN = f"{WORD} opennote"
REF_KINDS = ["evidence_key", "url", "source_key", "connector_label"]


async def _admin(db):
    return (await db.execute(select(User).where(User.username == "admin"))).scalar_one()


async def _workspace(db, user):
    project = await seed_workspace(db)
    db.add(UserProject(user_id=user.id, project_id=project, role="admin"))
    await db.flush()
    return project


async def _source(db, user, project, *, products=""):
    runtime, _, _ = build_runtime()
    authorized = await authorize_workspace(db, current_user=user, workspace_id=project)
    revision = await ingest_text_source(
        db, runtime=runtime, authorized=authorized, source_key="confluence.wiki.42", display_title="Handbook",
        declared_media_type="text/markdown", data=b"The failover handbook.\n", created_by=user.id,
        products=products, source_url=SOURCE_URL,
    )
    while await EvidenceProjector(runtime).project_once(db, worker_id="legacy-graph") is not None:
        pass
    connector = KnowledgeSourceConnector(project_id=project, connector_key="wiki", kind="confluence")
    db.add(connector)
    await db.flush()
    db.add(KnowledgeSourceSyncItem(
        connector_id=connector.id, project_id=project, external_id="42", source_key="confluence.wiki.42",
        state="active", last_outcome="ingested",
    ))
    await db.flush()
    return {
        "evidence_key": derive_evidence_key(revision.revision_id, 1),
        "url": SOURCE_URL,
        "source_key": "confluence.wiki.42",
        "connector_label": "confluence:42",
    }


async def _node(db, project, name, *refs):
    return await upsert_node(
        db, project_id=project, node_type="module", node_key=name.replace(" ", "-"), display_name=name,
        description=f"About {name}", source_refs=list(refs), embed=False, resolve_by_alias=False,
    )


async def _rows(db, project, ref):
    ticket = await _node(db, project, OPEN, "ticket:OPS-1")
    session = await _node(db, project, f"{WORD} opensession", "agent-session:s1")
    linked = await _node(db, project, SECRET, ref)
    for target, refs, text in (
        (session, ["ticket:OPS-1"], f"{WORD} openrelation"),
        (session, [ref], f"{WORD} linkedsecret relation"),
        (linked, ["ticket:OPS-1"], f"{WORD} openedge to linkedsecret"),
    ):
        await upsert_edge(
            db, project_id=project, edge_type="mentions" if ref in refs else "references", source_node_id=ticket.id,
            target_node_id=target.id, description=text, source_refs=refs, embed=False,
        )
    await add_claim(db, project_id=project, subject_node_id=ticket.id, statement="openfact",
                    source_refs=["ticket:OPS-1"])
    await add_claim(db, project_id=project, subject_node_id=ticket.id, statement="linkedsecret fact",
                    source_refs=[ref])
    for source_ref, text in (("agent-session:s1", f"{WORD} openpassage"), (ref, f"{WORD} linkedsecret passage")):
        db.add(KnowledgeChunk(project_id=project, source_ref=source_ref, text=text, content_hash="0" * 64))
    await db.commit()
    return ticket, linked


async def _preview(client, project):
    response = await client.post(PREVIEW, json={"query": WORD, "project_id": project, "mode": "mix"})
    assert response.status_code == 200
    return response.text


async def _mcp(db, user, project, node):
    found = await mcp_entity_search(db, user=user, arguments={"query": WORD, "project_id": project})
    substring = await mcp_entity_search(db, user=user, arguments={"query": WORD[2:6], "project_id": project})
    around = await mcp_entity_neighbors(db, user=user, arguments={"node": node.id})
    return str(found), str(substring), str(around)


async def _restrict(db, project, *emails):
    db.add(KnowledgeSourceAcl(project_id=project, source_key="confluence.wiki.42", restriction="restricted"))
    for email in emails:
        db.add(KnowledgeSourceAclPrincipal(
            project_id=project, source_key="confluence.wiki.42", principal_key=principal_key_for_email(email)
        ))
    await db.commit()


@pytest.mark.parametrize("kind", REF_KINDS)
async def test_revoked_source_leaves_both_paths_and_independent_rows_stay(admin_client, db, kind):
    user = await _admin(db)
    project = await _workspace(db, user)
    ticket, linked = await _rows(db, project, (await _source(db, user, project))[kind])
    before = [await _preview(admin_client, project), *await _mcp(db, user, project, ticket)]
    assert all("linkedsecret" in text for text in before)

    await _restrict(db, project)

    preview = await _preview(admin_client, project)
    assert "linkedsecret" not in preview
    for kept in ("opennote", "opensession", "openrelation", "openfact", "openpassage"):
        assert kept in preview
    found, substring, around = await _mcp(db, user, project, ticket)
    assert "linkedsecret" not in found + substring + around
    assert "opennote" in found and "opennote" in substring and "opensession" in around
    for name in (linked.id, linked.node_key, linked.display_name):
        denied = await mcp_entity_neighbors(db, user=user, arguments={"node": name})
        assert denied == {"error": f"Entity not found: {name}"}


async def test_an_admitted_reader_keeps_the_restricted_source_on_mcp(db):
    user = User(username="graph-reader", email="reader@example.com", password_hash="x", is_active=True)
    db.add(user)
    await db.flush()
    project = await _workspace(db, user)
    ticket, _ = await _rows(db, project, (await _source(db, user, project))["evidence_key"])
    await _restrict(db, project, "reader@example.com")
    assert all("linkedsecret" in text for text in await _mcp(db, user, project, ticket))


@pytest.mark.parametrize("kind", REF_KINDS)
async def test_a_revoked_binding_hides_rows_linked_to_the_library(admin_client, db, kind):
    user = await _admin(db)
    project, library = await _workspace(db, user), await _workspace(db, user)
    from app.models import Project

    for workspace in (project, library):
        (await db.get(Project, workspace)).config = {"data_policy": {"classification": "internal"}}
    refs = await _source(db, user, library, products="handbook")
    reader = await authorize_workspace(db, current_user=user, workspace_id=project)
    binding = await create_binding(
        db, reader=reader, source_workspace_id=library, products=["handbook"], reason="", user=user
    )
    ticket, _ = await _rows(db, project, refs[kind])
    before = [await _preview(admin_client, project), *await _mcp(db, user, project, ticket)]
    assert all("linkedsecret" in text for text in before)

    binding.products = ["other-product"]
    await db.commit()
    assert "linkedsecret" not in await _preview(admin_client, project)
    binding.products = ["handbook"]
    await revoke_binding(db, workspace=reader, binding_id=binding.id, user=user)
    await db.commit()
    after = [await _preview(admin_client, project), *await _mcp(db, user, project, ticket)]
    assert all("linkedsecret" not in text and "open" in text for text in after)


async def test_a_mixed_row_and_an_instance_global_row_follow_the_linked_source(admin_client, db):
    user = await _admin(db)
    project = await _workspace(db, user)
    key = (await _source(db, user, project))["evidence_key"]
    await _node(db, project, f"{WORD} mixedrow", "ticket:OPS-2", key)
    await _node(db, None, f"{WORD} globalrow", key)
    await _node(db, None, f"{WORD} openglobal", "ticket:OPS-3")
    await db.commit()
    visible = await _preview(admin_client, project)
    assert "mixedrow" in visible and "globalrow" in visible
    await _restrict(db, project)
    arguments = {"query": WORD, "project_id": project}
    hidden = await _preview(admin_client, project) + str(await mcp_entity_search(db, user=user, arguments=arguments))
    assert "mixedrow" not in hidden and "globalrow" not in hidden and "openglobal" in hidden


async def test_denied_rows_do_not_use_up_the_result_limit(db):
    user = await _admin(db)
    project = await _workspace(db, user)
    key = (await _source(db, user, project))["evidence_key"]
    for index in range(4):
        await _node(db, project, f"{WORD} a{index}", key)
    await _node(db, project, f"{WORD} zlast", "ticket:OPS-4")
    await _restrict(db, project)
    for query in (WORD, WORD[2:6]):
        found = await mcp_entity_search(db, user=user, arguments={"query": query, "project_id": project, "limit": 1})
        assert [item["display_name"] for item in found["items"]] == [f"{WORD} zlast"]
