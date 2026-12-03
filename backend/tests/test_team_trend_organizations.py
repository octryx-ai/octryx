from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import WorkItem
from app.models.runtime.team_facts import TeamFactDaily
from app.services.flows.trigger_dispatch import dispatch_pending, subscribe, unsubscribe
from app.services.observability.team_facts import customer_key
from app.services.observability.team_trends import record_team_facts
from app.services.secure_work.intake.jira_discovery import ORGANIZATION_SCHEMA, _field_roles
from app.services.secure_work.jira.jira_connector import _jira_search_fields
from app.services.secure_work.jira.jira_mapping import jira_issue_to_work_item_payload
from app.services.secure_work.jira_values import organization_value
from app.services.secure_work.servicenow.records import _fields
from tests.flow_support import connect, tickets  # noqa: F401 - fixture
from tests.test_flows_api import _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture

ACME = {"id": "7", "name": "Acme Retail"}


@pytest.fixture(autouse=True)
def trends():
    subscribe(record_team_facts)
    yield
    unsubscribe(record_team_facts)


def test_an_organisation_is_read_from_a_list_a_reference_or_a_name_and_nothing_is_guessed():
    assert organization_value([{"id": 7, "name": " Acme Retail "}, {"id": 8, "name": "Globex"}]) == ACME
    assert organization_value({"value": "a1b2", "display_value": "Globex"}) == {"id": "a1b2", "name": "Globex"}
    assert organization_value("Initech") == {"name": "Initech"}
    assert organization_value([]) is None and organization_value({"display_value": " "}) is None


def test_the_jira_organizations_field_is_found_by_its_schema_mapped_searched_and_kept_on_the_item():
    roles = {role["role"]: role["field"] for role in _field_roles([
        {"id": "customfield_10002", "name": "Customer organizations", "schema": {"custom": ORGANIZATION_SCHEMA}},
        {"id": "customfield_10050", "name": "Org notes", "schema": {"custom": "textfield"}}])}
    assert roles["organization_field"] == {"id": "customfield_10002", "name": "Customer organizations"}
    config = SimpleNamespace(project_id="p1", id="c1", connector_name="jira", connection_id=None,
                             source_instance="cloud", sync_options_json={},
                             field_mapping_json={"organization_field": "customfield_10002"})
    assert "customfield_10002" in _jira_search_fields(config).split(",")
    issue = {"key": "DESK-1", "fields": {"summary": "Printer on fire", "status": {"name": "Open"},
                                         "customfield_10002": [{"id": "7", "name": "Acme Retail"}]}}
    assert jira_issue_to_work_item_payload(issue, config)["source_fields_json"]["organization"] == ACME
    unmapped = SimpleNamespace(**{**vars(config), "field_mapping_json": {}})
    assert "organization" not in jira_issue_to_work_item_payload(issue, unmapped)["source_fields_json"]


def test_a_servicenow_record_keeps_its_company_as_the_organisation():
    assert _fields({"sys_id": "x1", "company": {"value": "c9", "display_value": "Globex"}}, "incident", "default")[
        "organization"] == {"id": "c9", "name": "Globex"}
    assert "organization" not in _fields({"sys_id": "x2", "company": ""}, "incident", "default")


@pytest.mark.asyncio
async def test_requests_count_per_organisation_and_only_without_one_per_requester(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    for number, requester in enumerate(("Pat Example", "Sam Example")):
        db.add(WorkItem(project_id=workspace_id, source_type="jira", source_key=f"DESK-{number}",
                        source_project_key="DESK", title="Printer on fire", reporter=requester,
                        source_fields_json={"organization": ACME}))
    db.add(WorkItem(project_id=workspace_id, source_type="servicenow", source_key="INC001", title="VPN down",
                    reporter="caller@globex.example", source_fields_json={"servicenow": {"organization": {
                        "name": "Globex"}}}))
    db.add(WorkItem(project_id=workspace_id, source_type="jira", source_key="DESK-9", source_project_key="DESK",
                    title="Lost badge", reporter="Lee Example"))
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)

    rows = (await db.execute(select(TeamFactDaily).where(TeamFactDaily.project_id == workspace_id,
                                                         TeamFactDaily.subject_kind != "team"))).scalars().all()
    opened = {(row.subject_kind, row.subject_key): row.opened for row in rows}
    globex = await customer_key(db, workspace_id, "servicenow", organisation_name="Globex")
    lee = await customer_key(db, workspace_id, "jsm", requester="Lee Example")
    assert opened == {("customer", "jsm:org:7"): 2, ("customer", globex): 1, ("requester", lee): 1}
    assert globex.startswith("p:") and "Globex" not in globex
