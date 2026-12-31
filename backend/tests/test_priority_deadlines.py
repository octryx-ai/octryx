"""Source-independent deadlines, including explicit removal on subsequent sync."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import WorkItem, WorkItemSyncConfig
from app.services.secure_work.deadlines import normalize_deadline, urgency
from app.services.secure_work.intake.pipeline import _upsert
from app.services.secure_work.jira.jira_connector import JIRA_SEARCH_FIELDS
from app.services.secure_work.jira.jira_mapping import jira_issue_to_work_item_payload
from app.services.secure_work.servicenow.records import RECORDS
from app.services.secure_work.servicenow.source import with_ref_ids
from tests.knowledge_evidence_seed_support import seed_workspace


@pytest.mark.parametrize("value", [None, "2025-02-29", "2030-01-01 08:00:00", "", {}, "2030-W02-3", "2030-01-01T08:00+00:71"])
def test_ambiguous_or_invalid_dates_are_not_deadlines(value):
    assert normalize_deadline(value) is None


def test_date_and_instant_have_different_expiry():
    now = datetime(2030, 2, 3, 12, tzinfo=UTC)
    window = timedelta(days=3)
    assert urgency(normalize_deadline("2030-02-03"), now, window) == "due_soon"
    assert urgency(normalize_deadline("2030-02-03T13:30:00+02:00"), now, window) == "overdue"
    assert urgency(normalize_deadline("2030-02-06T12:00:01Z"), now, window) is None


def test_jira_requests_and_maps_due_date():
    assert "duedate" in JIRA_SEARCH_FIELDS.split(",")
    config = WorkItemSyncConfig(project_id="w", sync_options_json={}, field_mapping_json={})
    payload = jira_issue_to_work_item_payload({"key": "A-1", "fields": {"duedate": "2030-01-02"}}, config)
    assert payload["source_fields_json"]["due_at"] == "2030-01-02"


@pytest.mark.asyncio
async def test_table_record_uses_raw_utc_then_removes_cleared_deadline(db):
    workspace = await seed_workspace(db)
    row = WorkItemSyncConfig(project_id=workspace)
    listed = SimpleNamespace(instance="test")
    record = {"sys_id": "abc", "number": "A1", "state": "open"}
    for value, expected in [({"value": "2030-01-02 16:00:00", "display_value": "17:00"}, "2030-01-02T16:00:00+00:00"),
                            (None, None)]:
        data = with_ref_ids(dict(record, due_date=value))
        payload = RECORDS.payload(row, listed, "incident", data, {})
        await _upsert(db, payload["source_type"], payload)
        await db.flush()
        item = (await db.scalars(select(WorkItem).where(WorkItem.project_id == workspace))).one()
        assert item.source_fields_json.get("due_at") == expected
