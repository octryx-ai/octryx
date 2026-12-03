from __future__ import annotations

import pytest

from app.models import Project, WorkflowRun
from app.services.flows.sources import offered_sources
from app.services.workflow_runs.graph import FAILED, SUCCEEDED
from app.services.workflow_runs.sources.contract import SourceContractError, SourceRequest, list_items
from app.services.workflow_runs.sources.gather import gather
from app.services.workspace_settings.glossary import GlossaryError, _require_bound_sources
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person

SOURCES = f"{FLOWS}/sources"
DESK_REQUEST = {"id": "trigger-event-1", "type": "work_item.created", "source": "jsm", "external": True,
                "subject": {"kind": "work_item", "id": "wi-7"}, "occurred_at": "2026-12-02T08:00:00",
                "data": {"id": "wi-7", "title": "Printer on floor 3 is offline", "kind": "request", "status": "Open",
                         "customer": "Acme desk", "updated_at": "2026-12-02T07:59:00", "link": "/chat?wi=7"}}
WEBHOOK = {"id": "trigger-event-2", "type": "webhook.alert", "source": "monitoring", "external": False,
           "subject": {"kind": "alert", "id": "a-1"}, "occurred_at": "2026-12-02T08:01:00", "data": {"severity": "p2"}}


def _run(workspace_id: str, events: list[dict] | None) -> WorkflowRun:
    return WorkflowRun(project_id=workspace_id, workflow_key="triage", workflow_kind="phased", status="running",
                       context={"trigger": "event", "trigger_events": events} if events is not None else {})


@pytest.mark.asyncio
async def test_gather_on_the_trigger_reads_exactly_the_changes_that_started_the_run(client, db, tickets):  # noqa: F811
    _member, _headers, workspace_id = await _person(client, db, "member")
    run = _run(workspace_id, [DESK_REQUEST, WEBHOOK])
    outcome, state = await gather(db, run, {"source": "trigger", "query": {}}, None)
    assert state == SUCCEEDED, outcome.reason
    entry = run.context["gathered"]["trigger"]
    desk, alert = entry["items"]
    assert (desk["id"], desk["title"], desk["customer"], desk["external"]) == (
        "wi-7", "Printer on floor 3 is offline", "Acme desk", True)
    assert desk["raw"] == {"type": "work_item.created", "source": "jsm", "previous": None}
    assert (alert["id"], alert["title"], alert["kind"], alert["external"]) == ("a-1", "webhook.alert", "alert", False)
    assert entry["external"] is True  # one item written outside the company makes the gathered set external
    for params, code in (({"source": "trigger"}, "source_needs_trigger"),  # by hand or on a schedule
                         ({"source": "trigger", "query": {"status": "Open"}}, "source_query_invalid")):
        refused, state = await gather(db, _run(workspace_id, None if code == "source_needs_trigger" else []), params,
                                      None)
        assert (state, refused.result["code"]) == (FAILED, code)
    with pytest.raises(SourceContractError) as refused:
        await list_items(db, "trigger", SourceRequest(workspace_id, {}, None, {}))
    assert refused.value.code == "source_needs_run"


@pytest.mark.asyncio
async def test_the_trigger_source_is_built_in_always_connected_and_a_flow_may_name_it(client, db, tickets):  # noqa: F811
    _admin, admin_headers, workspace_id = await _person(client, db, "admin")
    listed = (await client.get(SOURCES, params={"workspace_id": workspace_id}, headers=admin_headers)).json()
    trigger = next(source for source in listed["sources"] if source["key"] == "trigger")
    assert (trigger["bound"], trigger["available"], trigger["built_in"], trigger["external"]) == (True, True, True,
                                                                                                   False)
    assert all(source["built_in"] is False for source in listed["sources"] if source["key"] != "trigger")
    for bound in (False, True):
        refused = await client.put(SOURCES, params={"workspace_id": workspace_id},
                                   json={"source": "trigger", "bound": bound}, headers=admin_headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "flow_source_built_in")


@pytest.mark.asyncio
async def test_a_glossary_term_may_map_to_the_trigger_source(client, db, tickets):  # noqa: F811
    _member, _headers, workspace_id = await _person(client, db, "member")
    project = await db.get(Project, workspace_id)

    def mapped(source: str) -> list[dict]:
        return [{"term": "the request", "maps_to": {"source": source, "field": "kind", "value": "request"}}]

    _require_bound_sources(project, mapped("trigger"))
    with pytest.raises(GlossaryError):
        _require_bound_sources(project, mapped("servicenow"))


@pytest.mark.asyncio
async def test_only_a_flow_with_a_when_reads_the_trigger_source_on_every_path(client, db, tickets):  # noqa: F811
    _admin, headers, workspace_id = await _person(client, db, "admin")

    def needs_when(answer) -> bool:
        return (answer.status_code, answer.json()["detail"]["code"]) == (422, "flow_trigger_needs_when")

    template = _body(workspace_id)  # the new-brief form: a scheduled template
    template["params"]["sources"].append({"step": "change", "source": "trigger"})
    assert needs_when(await client.post(FLOWS, json=template, headers=headers))
    plain = {key: value for key, value in _body(workspace_id).items() if key not in ("template", "params")}
    line = [{"kind": "gather", "source": "trigger", "title": "The change"},
            {"kind": "compose", "instruction": "Say what changed."}]
    assert needs_when(await client.post(FLOWS, json={**plain, "blocks": line}, headers=headers))
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    draft, publish, when = (f"{FLOWS}/{flow['id']}/{path}" for path in ("draft", "publish", "when"))
    assert needs_when(await client.put(draft, json={"blocks": line}, headers=headers))
    on_change = {"when": [{"type": "work_item.status_changed"}]}
    assert (await client.put(when, json=on_change, headers=headers)).status_code == 200
    assert (await client.put(draft, json={"blocks": line}, headers=headers)).status_code == 200
    assert (await client.put(when, json={"when": []}, headers=headers)).status_code == 200  # only drafted so far
    assert needs_when(await client.post(publish, headers=headers))
    assert (await client.put(when, json=on_change, headers=headers)).status_code == 200
    assert (await client.post(publish, headers=headers)).json()["state"] == "published"
    assert needs_when(await client.put(when, json={"when": []}, headers=headers))


def test_flow_from_words_is_offered_the_trigger_source_only_for_a_flow_with_a_when():
    sources = [{"key": "jira", "bound": True, "available": True, "built_in": False},
               {"key": "trigger", "bound": True, "available": True, "built_in": True},
               {"key": "jsm", "bound": False, "available": True, "built_in": False}]
    assert [source["key"] for source in offered_sources(sources, starts_on_change=False)] == ["jira"]
    assert [source["key"] for source in offered_sources(sources, starts_on_change=True)] == ["jira", "trigger"]
