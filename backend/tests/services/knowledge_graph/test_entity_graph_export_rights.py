"""An entity-graph package leaves the source permissions behind, so it carries only rows every reader may see."""

from __future__ import annotations

import json

import pytest

from app.models import Project
from app.services.knowledge.access.portable_rows import PortableRowReader
from app.services.knowledge_graph import add_claim, upsert_edge, upsert_node
from app.services.knowledge_graph.federation import export_entity_graph_package
from tests.services.knowledge_graph import test_legacy_graph_source_access as linked_rows

pytestmark = pytest.mark.asyncio

EXPORT = "/admin/chat/api/panel/knowledge/entity-graph/federation/export"
ADMIN_EMAIL = "graph-admin@example.com"


async def _workspace(db):
    user = await linked_rows._admin(db)
    user.email = ADMIN_EMAIL
    return user, await linked_rows._workspace(db, user)


async def _node(db, project, key, **values):
    return await upsert_node(
        db, project_id=project, node_type="module", node_key=key, display_name=key, embed=False,
        resolve_by_alias=False, **values,
    )


async def _export(db, user, project, **options):
    return await export_entity_graph_package(
        db, source_instance="hub", project_id=project, visible=PortableRowReader(db, user, None), **options
    )


def _keys(package):
    return [node["node_key"] for node in package["nodes"]]


@pytest.fixture
def signing_key(monkeypatch):
    import app.config as config_module

    class Settings:
        knowledge_federation_signing_key = "integration-test-signing-key"

    monkeypatch.setattr(config_module, "get_settings", lambda: Settings())


@pytest.mark.parametrize("admitted", [False, True])
@pytest.mark.parametrize("kind", linked_rows.REF_KINDS)
async def test_the_route_withholds_a_restricted_source_even_from_an_admitted_admin(
    admin_client, db, signing_key, kind, admitted
):
    user, project = await _workspace(db)
    ref = (await linked_rows._source(db, user, project))[kind]
    await linked_rows._rows(db, project, ref)
    before = await admin_client.post(EXPORT, json={"project_id": project})
    assert before.status_code == 200 and "linkedsecret fact" in before.text

    await linked_rows._restrict(db, project, *([ADMIN_EMAIL] if admitted else []))
    response = await admin_client.post(EXPORT, json={"project_id": project})
    assert response.status_code == 200
    assert "linkedsecret" not in response.text
    for kept in ("opennote", "opensession", "openrelation", "openfact"):
        assert kept in response.text
    package = response.json()
    assert package["counts"] == {"nodes": 2, "edges": 1} and package["truncated"] is False


async def test_mixed_and_global_rows_follow_the_restricted_source(db):
    user, project = await _workspace(db)
    key = (await linked_rows._source(db, user, project))["evidence_key"]
    await _node(db, project, "mixed", source_refs=["ticket:OPS-1", key])
    await _node(db, None, "global-linked", source_refs=[key])
    await _node(db, None, "global-open", source_refs=["ticket:OPS-1"])
    assert _keys(await _export(db, user, project)) == ["mixed"]
    await linked_rows._restrict(db, project, user.email)
    assert _keys(await _export(db, user, project)) == []
    exported = _keys(await _export(db, user, None))
    assert "global-open" in exported and "global-linked" not in exported


async def test_a_global_row_linked_to_a_private_workspace_stays(db):
    user, project = await _workspace(db)
    key = (await linked_rows._source(db, user, project))["evidence_key"]
    await _node(db, None, "from-private", source_refs=[key])
    assert "from-private" in _keys(await _export(db, user, None))
    workspace = await db.get(Project, project)
    workspace.access_mode, workspace.owner_user_id = "private", user.id
    await db.flush()
    assert "from-private" not in _keys(await _export(db, user, None))


async def test_a_global_node_does_not_carry_rows_of_a_workspace(db):
    user, project = await _workspace(db)
    first, second = await _node(db, None, "global-a"), await _node(db, None, "global-b")
    await add_claim(db, project_id=project, subject_node_id=first.id, statement="workspacefact")
    await add_claim(db, project_id=None, subject_node_id=first.id, statement="globalfact")
    await upsert_edge(
        db, project_id=project, edge_type="owns", source_node_id=first.id, target_node_id=second.id,
        description="workspacerelation", embed=False,
    )
    text = json.dumps(await _export(db, user, None))
    assert "globalfact" in text and "workspacefact" not in text and "workspacerelation" not in text


@pytest.mark.parametrize("values", [
    {"classification": "confidential"},
    {"classification": "highly_confidential"},
    {"properties": {"sensitivity": "highly_confidential"}},
    {"properties": {"api_key": "value"}},
    {"properties": {"note": "sk-" + "a" * 24}},
    {"description": "use ghp_" + "a" * 36},
])
async def test_a_confidential_unknown_or_secret_node_stays(db, values):
    user, project = await _workspace(db)
    await _node(db, project, "open")
    await _node(db, project, "withheld", **values)
    assert _keys(await _export(db, user, project)) == ["open"]


async def test_secret_and_inactive_claims_and_edges_stay(db):
    user, project = await _workspace(db)
    first, second = await _node(db, project, "a"), await _node(db, project, "b")
    for statement in ("openfact", "Bearer " + "a" * 24, "retiredfact"):
        claim = await add_claim(db, project_id=project, subject_node_id=first.id, statement=statement)
    claim.status = "superseded"
    for edge_type, description in (("uses", "openedge"), ("calls", "sk-" + "a" * 24), ("owns", "retirededge")):
        edge = await upsert_edge(
            db, project_id=project, edge_type=edge_type, source_node_id=first.id, target_node_id=second.id,
            description=description, embed=False,
        )
    edge.status = "superseded"
    await db.flush()
    package = await _export(db, user, project)
    assert [claim["statement"] for claim in package["nodes"][0]["claims"]] == ["openfact"]
    assert [edge["description"] for edge in package["edges"]] == ["openedge"]


async def test_personal_data_never_becomes_a_shared_identity(db):
    user, project = await _workspace(db)
    for name in ("ada", "bob"):
        await upsert_node(
            db, project_id=project, node_type="person", node_key=name, display_name=f"{name}@example.com",
            description=f"Reach {name}@example.com", aliases=[f"{name}-login"], embed=False,
        )
    package = await _export(db, user, project)
    assert "@example.com" not in json.dumps(package)
    assert [(node["display_name"], node["aliases"]) for node in package["nodes"]] == [
        ("ada", ["ada", "ada-login"]), ("bob", ["bob", "bob-login"]),
    ]


async def test_truncation_counts_only_exportable_rows(db):
    user, project = await _workspace(db)
    for key in ("a-open", "c-open"):
        await _node(db, project, key)
    await _node(db, project, "b-withheld", classification="confidential")
    await _node(db, project, "d-withheld", classification="confidential")
    cut = await _export(db, user, project, max_nodes=1)
    assert _keys(cut) == ["a-open"] and cut["counts"]["nodes"] == 1 and cut["truncated"] is True
    full = await _export(db, user, project, max_nodes=2)
    assert _keys(full) == ["a-open", "c-open"] and full["truncated"] is False


async def test_withheld_rows_do_not_end_the_search_early(db, monkeypatch):
    monkeypatch.setattr("app.services.knowledge_graph.federation.export._BATCH", 2)
    user, project = await _workspace(db)
    for key in ("a", "b", "c"):
        await _node(db, project, key, classification="confidential")
    for key in ("d", "e", "f"):
        await _node(db, project, key)
    package = await _export(db, user, project, max_nodes=3)
    assert _keys(package) == ["d", "e", "f"] and package["truncated"] is False


async def test_an_export_without_a_row_filter_is_not_possible(db):
    with pytest.raises(TypeError):
        await export_entity_graph_package(db, source_instance="hub")
