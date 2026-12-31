from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import AuditLog, Project, WorkflowRun
from app.services.flows.generation import description_terms
from app.services.flows.generation_prompt import user_message
from app.services.workflow_runs.spec_studio.design import effective_design
from app.services.workflow_runs.spec_studio.gates import open_points
from app.services.workflow_runs.spec_studio.schema import validate_spec_studio
from app.services.workspace_glossary import lookup, run_glossary
from app.services.workspace_settings.glossary import GlossaryError, checked_entries, usable_mapping, validated
from tests.flow_post_support import FLOWS, flow_body, person
from tests.flow_support import SOURCE, gateway_model, tickets  # noqa: F401 - fixtures

ADMIN_GLOSSARY = "/api/v1/admin/workspaces/{}/glossary"
STUDIO = Path(__file__).parent / "fixtures/spec_studio/caf44/studio.json"


def test_entries_are_bounded_and_a_term_is_listed_once():
    entries = validated([{"term": "Customer request", "synonyms": ["Client ask"], "avoid": ["ticket"],
                          "maps_to": {"source": "jsm", "field": "kind", "value": "Service request"}}])
    assert entries[0]["maps_to"] == {"source": "jsm", "field": "kind", "value": "Service request"}
    for raw in ([{"term": ""}], [{"term": "a", "colour": "red"}], [{"term": "a"}, {"term": " A "}],
                [{"term": "a", "maps_to": {"source": "jsm", "field": "assignee", "value": "x"}}],
                [{"term": "a", "synonyms": ["x"] * 21}], [{"term": 7}], [{"term": "a", "definition": {"a": 1}}],
                "not a list"):
        with pytest.raises(GlossaryError):
            validated(raw)


def test_a_term_or_synonym_matches_whole_words_whatever_case_and_punctuation():
    entries = validated([{"term": "Customer request", "synonyms": ["Client ask"]}, {"term": "build"}])
    assert lookup(entries, "New CUSTOMER-requests?") == []  # a plural is another word
    assert [entry["term"] for entry in lookup(entries, "every new customer request, please")] == ["Customer request"]
    assert [entry["term"] for entry in lookup(entries, "CLIENT ASK! from yesterday")] == ["Customer request"]
    assert lookup(entries, "the rebuild failed") == []  # never part of a word


@pytest.mark.asyncio
async def test_a_workspace_admin_saves_it_audited_and_a_mapping_counts_only_when_the_data_has_it(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _admin, headers, workspace_id = await person(client, db, "admin")
    flow = (await client.post(FLOWS, json=flow_body(workspace_id), headers=headers)).json()["flow"]
    assert (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).status_code == 200  # gathers "issue"s
    body = {"entries": [
        {"term": "Problem", "definition": "A ticket of kind issue.", "synonyms": ["Outage"],
         "maps_to": {"source": SOURCE, "field": "kind", "value": "Issue"}},
        {"term": "Incident", "maps_to": {"source": SOURCE, "field": "kind", "value": "incident"}}]}
    saved = await client.put(ADMIN_GLOSSARY.format(workspace_id), json=body, headers=headers)
    assert saved.status_code == 200, saved.text
    verified = {entry["term"]: entry["maps_to"]["verified"] for entry in saved.json()["entries"]}
    assert verified == {"Problem": True, "Incident": False}
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == "workspace_glossary_changed"))).scalar_one()
    assert (audit.resource_id, audit.details) == (workspace_id, {"terms": 2, "added": 2, "removed": 0})

    unknown = {"entries": [{"term": "x", "maps_to": {"source": "nowhere", "field": "kind", "value": "y"}}]}
    refused = await client.put(ADMIN_GLOSSARY.format(workspace_id), json=unknown, headers=headers)
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "glossary_unknown_source"
    _member, member_headers, _ = await person(client, db, "member")
    assert (await client.put(ADMIN_GLOSSARY.format(workspace_id), json=body, headers=member_headers)).status_code \
        == 403
    assert (await client.get(ADMIN_GLOSSARY.format(workspace_id), headers=member_headers)).status_code == 403
    too_long = {"entries": [{"term": "x", "definition": "d" * 501}]}
    long_answer = await client.put(ADMIN_GLOSSARY.format(workspace_id), json=too_long, headers=headers)
    assert long_answer.status_code == 422 and long_answer.json()["detail"]["code"] == "glossary_invalid"

    project = await db.get(Project, workspace_id)
    entries = await checked_entries(db, project)
    assert [usable_mapping(entry) for entry in entries] == [
        {"source": SOURCE, "field": "kind", "value": "Issue"}, None]
    terms = description_terms(entries, "every morning: open outage and every incident")
    assert terms == [{"term": "Problem", "definition": "A ticket of kind issue.", "synonyms": ["Outage"],
                      "maps_to": {"source": SOURCE, "field": "kind", "value": "Issue"}},
                     {"term": "Incident", "definition": "", "synonyms": []}]
    assert json.loads(user_message("d", [], [], terms=terms))["terms"] == terms
    assert "terms" not in json.loads(user_message("d", [], []))

    run_id = (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).json()["run_id"]
    assert [entry["term"] for entry in run_glossary(await db.get(WorkflowRun, run_id))] == ["Problem", "Incident"]


@pytest.mark.asyncio
async def test_a_mapping_counts_once_a_later_run_gathers_its_value_and_no_longer_once_its_source_is_unbound(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _admin, headers, workspace_id = await person(client, db, "admin")
    flow = (await client.post(FLOWS, json=flow_body(workspace_id), headers=headers)).json()["flow"]
    body = {"entries": [{"term": "Problem", "maps_to": {"source": SOURCE, "field": "kind", "value": "Issue"}}]}
    saved = await client.put(ADMIN_GLOSSARY.format(workspace_id), json=body, headers=headers)
    assert saved.json()["entries"][0]["maps_to"]["verified"] is False
    assert (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).status_code == 200  # gathers "issue"s

    read = await client.get(ADMIN_GLOSSARY.format(workspace_id), headers=headers)
    assert read.json()["entries"][0]["maps_to"]["verified"] is True
    project = await db.get(Project, workspace_id)
    [term] = description_terms(await checked_entries(db, project), "every open problem")
    assert term["maps_to"] == {"source": SOURCE, "field": "kind", "value": "Issue"}
    project.config = {**dict(project.config), "flows": {**dict(project.config["flows"]), "sources": {}}}
    assert usable_mapping((await checked_entries(db, project))[0]) is None


def test_a_spec_using_a_word_the_workspace_avoids_has_an_open_point():
    record, problems = validate_spec_studio(json.loads(STUDIO.read_text(encoding="utf-8")))
    assert problems == []
    screen = record["screens"][0]
    screen["filled"].append({"type": "text", "text": "Open the ticket list"})
    glossary = [{"term": "Request", "avoid": ["ticket"], "synonyms": []}]
    texts = [point["text"] for point in open_points(record, {}, effective_design(record, {}), (), glossary)]
    assert f"{screen['name']}: 'ticket' is used; the Workspace's glossary says 'Request'." in texts
    assert not any("Workspace's glossary" in text for text in open_points(record, {}, effective_design(record, {})))
