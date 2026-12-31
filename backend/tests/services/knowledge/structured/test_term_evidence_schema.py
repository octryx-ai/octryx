"""A term that no label contains is described by what its readable sources state, and by nothing else."""

import pytest

from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge.runtime import get_evidence_runtime
from app.services.knowledge.structured.graph_schema import graph_schema
from app.services.knowledge.structured.term_evidence import states_term
from tests.services.knowledge.structured import test_structured_graph_surfacing as surfacing

# Only the description of the incident says this; no node label does.
TERM = "Quote Endpoint"


@pytest.fixture
def categorized(monkeypatch):
    monkeypatch.setattr(surfacing, "INCIDENT", surfacing.INCIDENT.replace(
        "- Table: incident\n", "- Table: incident\n- Category: Network\n- Subcategory: Port\n"))


async def test_a_term_without_label_matches_gets_the_taxonomy_its_records_state(db, categorized):
    _, auth = await surfacing._full(db)
    result = await graph_schema(db, auth, TERM)
    # The label-based counts keep their meaning.
    assert result["match_count"] == result["node_count"] == result["edge_count"] == 0
    assert result["classes"] == [] and result["relations"] == []
    assert result["source_count"] == 1

    assert result["taxonomy"]["basis"] == result["ontology"]["basis"] == "source_evidence"
    [pair] = result["taxonomy"]["pairs"]
    assert (pair["child"], pair["parent"], pair["count"], pair["status"]) == ("Port", "Network", 1, "suggested")
    assert pair["example"]["label"].startswith("INC0000105")
    assert "INC0000105" in pair["example"]["citation"]

    evidence = result["term_evidence"]
    # Services, groups and tickets named in the same source are relation targets, not facts about the term.
    assert [(row["type"], row["count"]) for row in evidence["classes"]] == [("Incident", 1)]
    assert evidence["source_count"] == evidence["node_count"] == 1
    assert evidence["edge_count"] == sum(row["count"] for row in evidence["relations"])
    checks = {(row["source"], row["relation"], row["target"]) for row in result["ontology"]["checks"]}
    assert {("Incident", "caused_by", "Change"), ("Incident", "affects_service", "Service")} <= checks
    assert all(row["example"]["citation"] for row in evidence["relations"])
    [described] = result["ontology"]["classes"]
    assert {"category", "subcategory", "state"} <= {row["name"] for row in described["attributes"]}
    assert "stub" not in {row["name"] for row in described["attributes"]}


async def test_records_without_categories_yield_no_invented_pairs(db):
    _, auth = await surfacing._full(db)
    result = await graph_schema(db, auth, TERM)
    assert result["taxonomy"]["distinct"] == 0 and result["taxonomy"]["pairs"] == []
    assert result["taxonomy"]["basis"] == "source_evidence"
    [incident] = result["term_evidence"]["classes"]
    assert {facet["field"] for facet in incident["facets"]} == {"state", "priority"}


async def test_a_restricted_source_contributes_no_term_evidence(db, categorized):
    _, auth = await surfacing._full(db)
    db.add(KnowledgeSourceAcl(project_id=auth.project_id, source_key="servicenow.sn.inc", restriction="restricted"))
    await db.commit()
    result = await graph_schema(db, auth, TERM)
    assert result["source_count"] == 0 and result["source_facets"] == []
    assert result["taxonomy"]["basis"] == "none" and result["taxonomy"]["pairs"] == []
    assert result["ontology"]["classes"] == result["ontology"]["checks"] == []
    assert result["term_evidence"]["node_count"] == result["term_evidence"]["edge_count"] == 0
    assert "Port" not in str(result) and "INC0000105" not in str(result)


async def test_label_matches_and_the_unscoped_schema_keep_their_own_basis(db, categorized):
    _, auth = await surfacing._full(db)
    matched = await graph_schema(db, auth, "inc0000105")
    assert matched["match_count"] > 0
    assert matched["taxonomy"]["basis"] == matched["ontology"]["basis"] == "label_matches"
    assert sum(row["count"] for row in matched["ontology"]["checks"]) == matched["edge_count"]
    everything = await graph_schema(db, auth)
    assert everything["term_evidence"] is None
    assert everything["taxonomy"]["basis"] == "workspace"
    assert sum(row["count"] for row in everything["ontology"]["checks"]) == everything["edge_count"]


async def test_source_metadata_never_becomes_a_taxonomy(db):
    user, auth = await surfacing._full(db)
    runtime = get_evidence_runtime()
    await ingest_text_source(
        db, runtime=runtime, authorized=auth, source_key="notes.plain", display_title="Network Port Handbook",
        declared_media_type="text/markdown", data=b"# Notes\n\nThe zebrafinch adapter is described here.\n",
        created_by=user.id, products=["spring-boot"], version="2.4",
    )
    while await EvidenceProjector(runtime).project_once(db, worker_id="test") is not None:
        pass
    result = await graph_schema(db, auth, "zebrafinch")
    assert result["source_count"] == 1
    found = {row["field"]: row["values"] for row in result["source_facets"]}
    assert found["product"] == [{"name": "spring-boot", "count": 1}]
    assert found["version"] == [{"name": "2.4", "count": 1}]
    assert found["family"] == [{"name": "document", "count": 1}]
    assert result["taxonomy"]["pairs"] == [] and result["taxonomy"]["basis"] == "none"
    assert result["term_evidence"]["classes"] == [] and result["term_evidence"]["source_count"] == 1


def test_only_a_facts_own_statement_puts_it_in_scope():
    assert states_term("Timeout", {"description": "Limits the Quote endpoint"}, "quote endpoint")
    assert states_term("Row", {"cells": ["a", "quote endpoint"]}, "quote endpoint")
    # A shared file path says where a setting is, not what it is about.
    assert not states_term("Timeout", {"path": "quote endpoint/app.ini"}, "quote endpoint")
    assert not states_term("Timeout", {"value": "quote endpoint", "redacted": True}, "quote endpoint")
    assert not states_term("Timeout", {"unit": None, "default": 5}, "quote endpoint")


async def test_record_type_hierarchy_requires_an_explicit_non_stub_subject():
    from app.services.knowledge.structured.term_evidence import record_hierarchy

    group = ("records", "WorkItem")
    result = record_hierarchy({group: {
        "a": {"stub": False, "type": "Request"},
        "b": {"stub": True, "type": "Private"},
        "c": {"type": "Unrelated"},
        "d": {"stub": False, "type": "Request", "category": "Service", "subcategory": "Access"},
    }})
    assert result[group]["a"] == {"category": "WorkItem", "subcategory": "Request"}
    assert result[group]["d"]["subcategory"] == "Access"
    assert set(result[group]) == {"a", "d"}
