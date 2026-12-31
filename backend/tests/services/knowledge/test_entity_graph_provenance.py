"""The admin entity graph calls a source reference verified only when the ledger resolves it for this viewer."""

from __future__ import annotations

import pytest

from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge_graph import add_claim, upsert_edge, upsert_node
from app.services.knowledge_graph.visualization import build_entity_graph, get_entity_node_detail
from app.web.routers import panel_entity_graph
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.support.knowledge_evidence_ledger_support import FIRST, SECOND, _authorized, _ingest

pytestmark = pytest.mark.asyncio

TITLE = "Quarterly failover handbook"
URL = "/admin/chat/api/panel/knowledge/entity-graph"


async def _publish(db, runtime, authorized, payload):
    revision = await _ingest(db, runtime, authorized, payload, title=TITLE)
    await EvidenceProjector(runtime).project_once(db, worker_id="provenance")
    return revision


async def _evidence(db):
    project_id = await seed_workspace(db)
    authorized = await _authorized(db, project_id)
    runtime, _, _ = build_runtime()
    revision = await _publish(db, runtime, authorized, FIRST)
    return project_id, authorized, runtime, derive_evidence_key(revision.revision_id, 1)


async def _graph(db, project_id, *refs):
    nodes = [
        await upsert_node(
            db, project_id=project_id, node_type="module", node_key=f"module-{name}", display_name=name,
            source_refs=list(refs), embed=False, resolve_by_alias=False,
        )
        for name in ("provenance-a", "provenance-b")
    ]
    await upsert_edge(
        db, project_id=project_id, edge_type="depends_on", source_node_id=nodes[0].id, target_node_id=nodes[1].id,
        source_refs=list(refs), embed=False,
    )
    await add_claim(
        db, project_id=project_id, subject_node_id=nodes[0].id, statement="Runs a failover", source_refs=list(refs)
    )
    await db.commit()
    return nodes[0]


async def _responses(client, node):
    graph = await client.get(URL, params={"focus_node_id": node.id, "max_nodes": 20})
    detail = await client.get(f"{URL}/node/{node.id}")
    assert graph.status_code == detail.status_code == 200
    return graph, detail


async def _assert_hidden(client, node):
    graph = await client.get(URL, params={"focus_node_id": node.id, "max_nodes": 20})
    assert graph.status_code == 200 and graph.json()["nodes"] == graph.json()["edges"] == []
    detail = await client.get(f"{URL}/node/{node.id}")
    assert detail.status_code == 404
    return graph.json(), detail.json()["detail"]


async def _provenances(client, node):
    graph, detail = await _responses(client, node)
    [edge] = graph.json()["edges"]
    body = detail.json()
    [claim], [relation] = body["claims"], body["relations"]
    return [item["provenance"] for item in (edge, body, claim, relation)]


async def test_a_current_readable_key_is_verified_next_to_an_unverified_label(admin_client, db):
    project_id, _auth, _runtime, key = await _evidence(db)
    node = await _graph(db, project_id, key, "ticket:OPS-1")

    for provenance in await _provenances(admin_client, node):
        assert provenance["state"] == "partially_verified" and provenance["unverified_count"] == 1
        [citation] = provenance["citations"]
        assert citation["evidence_key"] == key and citation["source_title"] == TITLE
        assert citation["revision_id"] and "text" not in citation

    graph, detail = await _responses(admin_client, node)
    [edge] = graph.json()["edges"]
    # The legacy field only returns references the viewer can resolve.
    assert edge["basis"] == "evidenced" and set(edge["source_refs"]) == {key}
    assert set(detail.json()["source_refs"]) == {key}
    assert "Zurich datacenter" not in graph.text + detail.text


async def test_only_resolved_references_make_a_row_verified(admin_client, db):
    project_id, _auth, _runtime, key = await _evidence(db)
    node = await _graph(db, project_id, key)
    assert {p["state"] for p in await _provenances(admin_client, node)} == {"verified"}


async def test_a_row_of_a_superseded_revision_is_hidden(admin_client, db):
    project_id, authorized, runtime, key = await _evidence(db)
    node = await _graph(db, project_id, key)
    await _publish(db, runtime, authorized, SECOND)
    await _assert_hidden(admin_client, node)


async def test_a_restricted_source_looks_like_a_missing_one_even_to_an_admin(admin_client, db):
    project_id, _auth, _runtime, key = await _evidence(db)
    node = await _graph(db, project_id, key)
    db.add(KnowledgeSourceAcl(project_id=project_id, source_key="runbook", restriction="restricted"))
    await db.commit()
    restricted = await _assert_hidden(admin_client, node)

    other_id = await seed_workspace(db)
    missing = await _graph(db, other_id, "0" * 32 + ":1")
    assert restricted == await _assert_hidden(admin_client, missing)


@pytest.mark.parametrize("scope", ["other_workspace", "instance_global"])
async def test_a_key_resolves_only_in_the_workspace_of_its_row(admin_client, db, scope):
    _project_id, _auth, _runtime, key = await _evidence(db)
    row_project = await seed_workspace(db) if scope == "other_workspace" else None
    node = await _graph(db, row_project, key)
    if row_project:
        await _assert_hidden(admin_client, node)
        return
    assert {p["state"] for p in await _provenances(admin_client, node)} == {"unverified"}
    graph, detail = await _responses(admin_client, node)
    assert TITLE not in graph.text + detail.text


async def test_references_resolve_in_one_batch_and_labels_never_reach_the_ledger(admin_client, db, monkeypatch):
    project_id, _auth, _runtime, key = await _evidence(db)
    calls = []
    resolve = panel_entity_graph.resolve_citations

    async def recorded(session, workspace_id, keys, **options):
        calls.append((workspace_id, keys))
        return await resolve(session, workspace_id, keys, **options)

    monkeypatch.setattr(panel_entity_graph, "resolve_citations", recorded)
    labelled = await _graph(db, await seed_workspace(db), "repo:octo/app", "release:APP:1", "doc:a-title")
    assert {p["state"] for p in await _provenances(admin_client, labelled)} == {"unverified"}
    assert calls == []

    cited = await _graph(db, project_id, key, "repo:octo/app")
    assert (await admin_client.get(f"{URL}/node/{cited.id}")).status_code == 200
    assert calls == [(project_id, (key,))]


async def test_without_a_viewer_nothing_is_verified_and_no_reference_is_its_own_state(db):
    project_id, _auth, _runtime, key = await _evidence(db)
    node = await _graph(db, project_id, key)
    detail = await get_entity_node_detail(db, node_id=node.id)
    graph = await build_entity_graph(db, project_id=project_id, focus_node_id=node.id)
    assert detail["provenance"]["state"] == graph["edges"][0]["provenance"]["state"] == "unverified"

    bare = await _graph(db, await seed_workspace(db))
    detail = await get_entity_node_detail(db, node_id=bare.id)
    assert detail["provenance"] == {"state": "none", "unverified_count": 0, "citations": []}


async def test_list_verifies_the_same_refs_and_hides_legacy_titles(db):
    from app.services.knowledge_graph.visualization.listing import list_entity_graph

    project, _, _, key = await _evidence(db)
    await _graph(db, project, key, "doc:Private label")

    async def lookup(workspace, candidates):
        assert workspace == project and key in candidates
        return {key: {"evidence_key": key}}

    for kind in ("claims", "evidenced_relations"):
        listing = await list_entity_graph(db, project_id=project, kind=kind, lookup=lookup)
        [item] = listing["items"]
        assert item["source_refs"] == [key]
        assert item["provenance"]["state"] == "partially_verified"
        assert "Private label" not in str(listing)


@pytest.mark.parametrize("scenario", ["current", "restricted", "superseded", "ambiguous", "mixed"])
async def test_origin_links_do_not_verify_a_claim(admin_client, db, scenario):
    from app.models.project.knowledge_evidence import KnowledgeSourceRevisionOrigin

    project = await seed_workspace(db)
    auth = await _authorized(db, project)
    runtime, _, _ = build_runtime()
    url = "https://example.org/manual"
    revision = await _publish(db, runtime, auth, FIRST)
    db.add(KnowledgeSourceRevisionOrigin(project_id=project, revision_id=revision.revision_id, source_url=url))
    if scenario == "restricted":
        db.add(KnowledgeSourceAcl(project_id=project, source_key="runbook", restriction="restricted"))
    elif scenario == "superseded":
        await _publish(db, runtime, auth, SECOND)
    elif scenario == "ambiguous":
        other = await _ingest(db, runtime, auth, SECOND, source_key="other")
        await EvidenceProjector(runtime).project_once(db, worker_id="provenance")
        db.add(KnowledgeSourceRevisionOrigin(project_id=project, revision_id=other.revision_id, source_url=url))
    await db.commit()
    keys = [derive_evidence_key(revision.revision_id, 1)] if scenario == "mixed" else []
    node = await _graph(db, project, url, *keys)
    if scenario == "restricted":
        await _assert_hidden(admin_client, node)
        return
    for item in await _provenances(admin_client, node):
        assert item["unverified_count"] == 1
        assert len(item["citations"]) == len(keys)
        if scenario in ("current", "mixed"):
            assert item["state"] == ("partially_verified" if keys else "source_only")
            [link] = item["source_links"]
            assert link["source_url"] == url and link["revision_id"] == revision.revision_id
            assert "evidence_key" not in link
        else:
            assert item["state"] == "unverified" and "source_links" not in item
    if scenario not in ("current", "mixed"):
        graph, detail = await _responses(admin_client, node)
        assert url not in graph.text + detail.text


async def test_legacy_reference_is_scoped_to_the_exact_edge_and_current_passage(admin_client, db):
    from app.models.project.knowledge_evidence import KnowledgeSourceRevisionOrigin

    project = await seed_workspace(db)
    auth = await _authorized(db, project)
    runtime, _, _ = build_runtime()
    url = "https://example.org/source"
    revision = await _publish(db, runtime, auth, b"See ITEM-174 and ITEM-275 for details.")
    db.add(KnowledgeSourceRevisionOrigin(project_id=project, revision_id=revision.revision_id, source_url=url))
    nodes = [
        await upsert_node(
            db, project_id=project, node_type="module", node_key=f"entry-{i}", display_name=label,
            source_refs=[url], embed=False, resolve_by_alias=False,
        )
        for i, label in enumerate((TITLE, "ITEM-174", "ITEM-27", "ITEM-275"))
    ]
    for peer, kind in zip(nodes[1:], ("references", "references", "depends_on"), strict=True):
        await upsert_edge(db, project_id=project, edge_type=kind, source_node_id=nodes[0].id,
                          target_node_id=peer.id, source_refs=[url], embed=False)
    await db.commit()
    graph, detail = await _responses(admin_client, nodes[0])
    for items in (graph.json()["edges"], detail.json()["relations"]):
        assert sorted(item["provenance"]["state"] for item in items) == ["source_only", "source_only", "verified"]
        [proof] = [c for item in items for c in item["provenance"]["citations"]]
        assert proof["scope"] == "literal_reference"
        assert proof["evidence_key"] == derive_evidence_key(revision.revision_id, 1)
    db.add(KnowledgeSourceAcl(project_id=project, source_key="runbook", restriction="restricted"))
    await db.commit()
    await _assert_hidden(admin_client, nodes[0])


async def test_repository_paths_are_not_text_citations():
    from app.services.knowledge.ledger.references import _contains_path
    from app.services.knowledge_graph.visualization.provenance import provenance_of

    assert _contains_path("lib/io", "lib/io/file", "group/lib", "io/file")
    assert not _contains_path("lib/i", "lib/io/file", "group/lib", "io/file")
    assert not _contains_path("lib", "lib/io/file", "group/other", "io/file")
    assert not _contains_path("lib", "lib/../file", "group/lib", "../file")
    path = {"scope": "repository_path", "revision_id": "current"}
    result = provenance_of(["url"], {"url": path})
    assert result["state"] == "repository_path" and result["path_evidence"] == [path]
    assert not result["citations"]
