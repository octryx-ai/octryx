"""A claim is readable only with its own sources, its subject and its object; the preview, node detail and MCP agree."""

from __future__ import annotations

import json

import pytest

from app.models import User
from app.services.knowledge.access.linked_rows import LinkedRowReader
from app.services.knowledge.access.portable_rows import PortableRowReader
from app.services.knowledge_graph import add_claim, get_claims_for_node, upsert_node
from app.services.knowledge_graph.federation import export_entity_graph_package
from app.services.knowledge_graph.visualization import build_entity_graph, get_entity_node_detail, list_entity_graph
from app.services.knowledge_retrieval import retrieve_knowledge
from tests.services.knowledge_graph import test_legacy_graph_source_access as seed

pytestmark = pytest.mark.asyncio

DETAIL = "/admin/chat/api/panel/knowledge/entity-graph/node"
HIDDEN = "linkedsecret"
TICKET = "ticket:OPS-1"


async def _claim(db, project, subject, statement, *refs, target=None):
    return await add_claim(
        db, project_id=project, subject_node_id=subject.id, statement=statement, source_refs=list(refs or (TICKET,)),
        object_node_id=target.id if target else None,
    )


async def _prepared(db, kind="evidence_key"):
    user = await seed._admin(db)
    project = await seed._workspace(db, user)
    ref = (await seed._source(db, user, project))[kind]
    subject = await seed._node(db, project, seed.OPEN, TICKET)
    return user, project, ref, subject


async def _preview(client, project):
    response = await client.post(seed.PREVIEW, json={"query": seed.WORD, "project_id": project, "mode": "mix"})
    assert response.status_code == 200
    return response.json()


def _statements(preview):
    return sorted(fact["statement"] for fact in preview["facts"])


async def _statements_for(db, node, visible=None):
    return sorted(claim.statement for claim in await get_claims_for_node(db, node_id=node.id, visible=visible))


@pytest.mark.parametrize("kind", seed.REF_KINDS)
async def test_a_denied_object_hides_the_claim_on_every_surface(admin_client, db, kind):
    user, project, ref, subject = await _prepared(db, kind)
    linked = await seed._node(db, project, f"{HIDDEN} target", ref)
    mixed = await seed._node(db, project, f"{HIDDEN} mixed", TICKET, ref)
    shared = await seed._node(db, None, "opentarget", TICKET)
    await _claim(db, project, subject, "openfact")
    await _claim(db, project, subject, "openfact on a target", target=shared)
    await _claim(db, project, subject, f"{HIDDEN} object", target=linked)
    await _claim(db, project, subject, f"{HIDDEN} mixed object", target=mixed)
    await _claim(db, project, subject, f"{HIDDEN} mixed sources", TICKET, ref)
    await db.commit()
    assert len((await _preview(admin_client, project))["facts"]) == 5

    await seed._restrict(db, project)

    preview = await _preview(admin_client, project)
    assert _statements(preview) == ["openfact", "openfact on a target"]
    assert HIDDEN not in json.dumps(preview)
    detail = (await admin_client.get(f"{DETAIL}/{subject.id}")).json()
    assert sorted(claim["statement"] for claim in detail["claims"]) == _statements(preview)
    assert detail["total_claims"] == len(preview["facts"])
    assert HIDDEN not in "".join(await seed._mcp(db, user, project, subject))


async def test_a_denied_subject_hides_its_claims(admin_client, db):
    user, project, ref, subject = await _prepared(db)
    linked = await seed._node(db, project, seed.SECRET, ref)
    await _claim(db, project, linked, f"{HIDDEN} subject", target=subject)
    await seed._restrict(db, project)
    assert await _statements_for(db, linked, LinkedRowReader(db, user, [project])) == []
    assert HIDDEN not in json.dumps(await _preview(admin_client, project))
    assert HIDDEN not in "".join(await seed._mcp(db, user, project, subject))


@pytest.mark.parametrize("filtered", [True, False])
async def test_a_claim_leaves_with_its_retired_node(db, filtered):
    user, project, _, subject = await _prepared(db)
    visible = LinkedRowReader(db, user, [project]) if filtered else None
    target = await seed._node(db, project, "target", TICKET)
    await _claim(db, project, subject, "openfact")
    await _claim(db, project, subject, "on the target", target=target)
    assert await _statements_for(db, subject, visible) == ["on the target", "openfact"]

    target.status = "retired"
    await db.flush()
    assert await _statements_for(db, subject, visible) == ["openfact"]
    found = await retrieve_knowledge(db, query=seed.WORD, project_ids=[project], visible=visible)
    assert _statements(found) == ["openfact"]

    target.status, subject.status = "active", "merged"
    await db.flush()
    assert await _statements_for(db, subject, visible) == []


async def test_hidden_claims_do_not_use_up_the_fact_limit(admin_client, db):
    _, project, ref, subject = await _prepared(db)
    denied = await seed._node(db, project, f"{HIDDEN} target", ref)
    retired = await seed._node(db, project, f"{HIDDEN} retired", TICKET)
    retired.status = "retired"
    for index in range(14):
        await _claim(db, project, subject, f"{HIDDEN} {index}", target=denied if index % 2 else retired)
    await _claim(db, project, subject, "openfact")
    await db.commit()
    await seed._restrict(db, project)
    assert _statements(await _preview(admin_client, project)) == ["openfact"]


async def test_an_admitted_reader_keeps_claims_on_restricted_nodes(db):
    user = User(username="claim-reader", email="claims@example.com", password_hash="x", is_active=True)
    db.add(user)
    await db.flush()
    project = await seed._workspace(db, user)
    ref = (await seed._source(db, user, project))["evidence_key"]
    subject = await seed._node(db, project, seed.OPEN, TICKET)
    target = await seed._node(db, project, "target", ref)
    await _claim(db, project, subject, "on the target", target=target)
    await seed._restrict(db, project, "claims@example.com")
    assert await _statements_for(db, subject, LinkedRowReader(db, user, [project])) == ["on the target"]


async def _admin_views(db, project, node, visible=None):
    detail = await get_entity_node_detail(db, node_id=node.id, visible=visible)
    graph = await build_entity_graph(db, project_id=project, visible=visible)
    page = await list_entity_graph(db, kind="claims", project_id=project, visible=visible)
    shown = sorted(claim["statement"] for claim in detail["claims"])
    assert sorted(item["statement"] for item in page["items"]) == shown
    assert detail["total_claims"] == page["total"] == graph["stats"]["total_claims"] == len(shown)
    return shown


async def _exported(db, user, project, **options):
    package = await export_entity_graph_package(
        db, source_instance="hub", project_id=project, visible=PortableRowReader(db, user, None), **options
    )
    return sorted(claim["statement"] for node in package["nodes"] for claim in node["claims"])


@pytest.mark.parametrize("status", ["retired", "merged"])
@pytest.mark.parametrize("filtered", [True, False])
async def test_admin_views_and_totals_drop_a_claim_on_an_inactive_object(db, filtered, status):
    user, project, _, subject = await _prepared(db)
    visible = LinkedRowReader(db, user, [project]) if filtered else None
    target = await seed._node(db, project, "target", TICKET)
    await _claim(db, project, subject, "openfact")
    await _claim(db, project, subject, "on the target", target=target)
    assert await _admin_views(db, project, subject, visible) == ["on the target", "openfact"]
    target.status = status
    await db.flush()
    assert await _admin_views(db, project, subject, visible) == ["openfact"]
    assert await _statements_for(db, subject, visible) == ["openfact"]


async def test_claims_on_inactive_objects_do_not_use_up_the_detail_limit(db):
    _, project, _, subject = await _prepared(db)
    retired = await seed._node(db, project, "retired", TICKET)
    retired.status = "retired"
    await _claim(db, project, subject, "openfact")
    for index in range(41):
        await _claim(db, project, subject, f"{HIDDEN} {index}", target=retired)
    assert await _admin_views(db, project, subject) == ["openfact"]


async def test_a_claim_on_an_excluded_workspace_leaves_the_admin_views(db):
    user, project, _, subject = await _prepared(db)
    other = await seed._workspace(db, user)
    foreign = await seed._node(db, other, "foreign", TICKET)
    await _claim(db, None, subject, f"{HIDDEN} foreign", target=foreign)
    await _claim(db, None, subject, "openfact")
    excluded = frozenset({other})
    detail = await get_entity_node_detail(db, node_id=subject.id, exclude_project_ids=excluded)
    page = await list_entity_graph(db, kind="claims", exclude_project_ids=excluded, page_size=200)
    assert [claim["statement"] for claim in detail["claims"]] == ["openfact"] and detail["total_claims"] == 1
    assert HIDDEN not in json.dumps(page)


async def test_a_type_filter_selects_the_subject_and_not_the_object(db):
    _, project, _, subject = await _prepared(db)
    team = await upsert_node(
        db, project_id=project, node_type="team", node_key="team", display_name="team", embed=False,
    )
    await _claim(db, project, subject, "owned by the team", target=team)
    for node_type, total in (("module", 1), ("team", 0)):
        page = await list_entity_graph(db, kind="claims", project_id=project, node_types=[node_type])
        assert page["total"] == total


@pytest.mark.parametrize("admitted", [True, False])
@pytest.mark.parametrize("kind", seed.REF_KINDS)
async def test_the_export_withholds_claims_on_a_restricted_object(db, kind, admitted):
    user, project, ref, subject = await _prepared(db, kind)
    user.email = "claim-admin@example.com"
    linked = await seed._node(db, project, f"{HIDDEN} target", ref)
    shared = await seed._node(db, None, "opentarget", TICKET)
    await _claim(db, project, subject, "openfact")
    await _claim(db, project, subject, "openfact on a target", target=shared)
    await _claim(db, project, subject, f"{HIDDEN} object", target=linked)
    assert len(await _exported(db, user, project)) == 3
    await seed._restrict(db, project, *([user.email] if admitted else []))
    assert await _exported(db, user, project) == ["openfact", "openfact on a target"]


@pytest.mark.parametrize("scope", ["own", "global"])
@pytest.mark.parametrize("values", [
    {"classification": "confidential"},
    {"properties": {"api_key": "value"}},
    {"node_key": "ghp_" + "a" * 36},
    {"status": "retired"},
])
async def test_the_export_withholds_claims_on_an_object_that_may_not_leave(db, values, scope):
    user, project, _, subject = await _prepared(db)
    target = await seed._node(db, project if scope == "own" else None, "target", TICKET)
    await _claim(db, project, subject, "openfact")
    await _claim(db, project, subject, "on the target", target=target)
    assert await _exported(db, user, project) == ["on the target", "openfact"]
    for name, value in values.items():
        setattr(target, name, value)
    await db.flush()
    assert await _exported(db, user, project) == ["openfact"]


async def test_the_export_withholds_claims_on_an_object_of_another_workspace(db):
    user, project, _, subject = await _prepared(db)
    foreign = await seed._node(db, await seed._workspace(db, user), "foreign", TICKET)
    await _claim(db, project, subject, f"{HIDDEN} foreign", target=foreign)
    await _claim(db, project, subject, "openfact")
    assert await _exported(db, user, project) == ["openfact"]


async def test_the_export_checks_objects_across_batches_and_outside_the_package(db, monkeypatch):
    monkeypatch.setattr("app.services.knowledge_graph.federation.export._BATCH", 2)
    user, project, _, subject = await _prepared(db)
    team = await upsert_node(
        db, project_id=project, node_type="team", node_key="team", display_name="team", embed=False,
    )
    hidden = await seed._node(db, project, "hidden", TICKET)
    hidden.classification = "confidential"
    for index in range(3):
        await _claim(db, project, subject, f"open {index}", target=team)
        await _claim(db, project, subject, f"{HIDDEN} {index}", target=hidden)
    assert await _exported(db, user, project, node_types=["module"]) == ["open 0", "open 1", "open 2"]
