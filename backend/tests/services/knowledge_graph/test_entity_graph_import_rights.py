"""An import makes rows readable by everyone, so a package must prove that they were cleared for that."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import KnowledgeClaim, KnowledgeGraphEdge, KnowledgeGraphNode
from app.services.knowledge.access.portable_rows import PortableRowReader
from app.services.knowledge_graph import upsert_node
from app.services.knowledge_graph.federation import (
    EntityGraphPackageError,
    export_entity_graph_package,
    import_entity_graph_package,
    sign_entity_graph_package,
)
from tests.services.knowledge_graph import test_legacy_graph_source_access as linked_rows

pytestmark = pytest.mark.asyncio

KEY = "integration-test-signing-key"
CLEARED = {"policy_engine": "entity_graph_export_control.v1"}


def _entry(key, classification="internal", **values):
    return {
        "node_type": "module", "node_key": key, "display_name": key, "description": f"About {key}",
        "classification": classification, "properties": {}, "aliases": [], "claims": [], **values,
    }


def _package(*nodes, edges=(), **values):
    return {
        "format": "entity-graph-package/v1", "source_instance": "hub", "nodes": list(nodes), "edges": list(edges),
        **values,
    }


async def _import(db, package):
    return await import_entity_graph_package(db, sign_entity_graph_package(package, signing_key=KEY), signing_key=KEY)


async def _stored(db, column):
    return set((await db.execute(select(column))).scalars().all())


async def test_an_earlier_package_brings_in_only_what_it_calls_public(db):
    claim = {"claim_type": "fact", "statement": "unproven fact"}
    edge = {"source": "module:old-public", "target": "module:old-public-b", "edge_type": "uses", "description": "unproven"}
    result = await _import(db, _package(
        _entry("old-public", "public", claims=[claim]), _entry("old-public-b", "public"), _entry("old-internal"),
        _entry("old-unlabelled", None), edges=[edge],
    ))
    assert result["nodes_created"] == 2
    assert result["withheld"] == {"nodes": 2, "claims": 1, "edges": 1}
    keys = await _stored(db, KnowledgeGraphNode.node_key)
    assert {"old-public", "old-public-b"} <= keys and not {"old-internal", "old-unlabelled"} & keys
    assert "unproven fact" not in await _stored(db, KnowledgeClaim.statement)
    assert "unproven" not in await _stored(db, KnowledgeGraphEdge.description)


async def test_a_cleared_package_is_still_checked_row_by_row(db):
    secret = "sk-" + "a" * 24
    result = await _import(db, _package(
        _entry("new-open", claims=[{"statement": "openfact"}, {"statement": secret}]),
        _entry("new-confidential", "confidential"), _entry("new-unknown", "highly_confidential"),
        _entry("new-secret", properties={"note": secret}),
        edges=[{"source": "module:new-open", "target": "module:new-open", "edge_type": "uses", "description": secret}],
        export_control=CLEARED,
    ))
    assert result["nodes_created"] == 1 and result["claims_added"] == 1 and result["edges_upserted"] == 0
    assert result["withheld"] == {"nodes": 3, "claims": 1, "edges": 1}


async def test_a_confidential_entry_does_not_merge_into_a_local_node(db):
    local = await upsert_node(
        db, project_id=None, node_type="module", node_key="shared", description="Local", embed=False
    )
    await _import(db, _package(_entry("shared", "confidential", description="leak"), export_control=CLEARED))
    await db.refresh(local)
    assert local.description == "Local"


async def test_the_clearance_is_covered_by_the_signature(db):
    signed = sign_entity_graph_package(_package(_entry("forged")), signing_key=KEY)
    with pytest.raises(EntityGraphPackageError):
        await import_entity_graph_package(db, {**signed, "export_control": CLEARED}, signing_key=KEY)


async def test_an_export_stays_importable_and_free_of_the_restricted_source(db):
    user = await linked_rows._admin(db)
    user.email = "graph-admin@example.com"
    project = await linked_rows._workspace(db, user)
    ref = (await linked_rows._source(db, user, project))["evidence_key"]
    await linked_rows._rows(db, project, ref)
    await linked_rows._restrict(db, project, user.email)
    package = await export_entity_graph_package(
        db, source_instance="hub", project_id=project, visible=PortableRowReader(db, user, None)
    )
    assert package["export_control"] == CLEARED
    for node in package["nodes"]:
        node.update(node_key=node["node_key"] + "-copy", display_name="copy " + node["display_name"], aliases=[])
    package["edges"] = []
    result = await _import(db, package)
    assert result["nodes_created"] == 2 and result["withheld"] == {"nodes": 0, "claims": 0, "edges": 0}
    imported = (await db.execute(
        select(KnowledgeGraphNode).where(KnowledgeGraphNode.source_refs.is_not(None))
    )).scalars().all()
    copies = [node for node in imported if node.node_key.endswith("-copy")]
    assert len(copies) == 2 and all("linkedsecret" not in f"{node.display_name} {node.description}" for node in copies)
