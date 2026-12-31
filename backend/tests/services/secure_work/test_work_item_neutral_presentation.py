"""Work item lists, filters, details and serialization work for every source without tracker code."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Project, WorkItem, WorkItemStateEvent
from app.services.secure_work.jira.jira_filters import issue_matches_filters
from app.services.secure_work.serializers import (
    serialize_state_event,
    serialize_transition_preview,
    serialize_work_item,
)
from app.services.secure_work.work_item_lifecycle import get_work_item_lifecycle
from app.services.secure_work.work_item_listing import list_work_items, serialize_work_item_row

PACKAGE = "app.services.secure_work"
NEUTRAL_MODULES = (
    "work_item_listing", "serializers", "work_item_lifecycle",
    "work_item_values", "work_item_filters", "work_item_details",
)


@pytest.mark.parametrize("name", NEUTRAL_MODULES)
def test_shared_work_modules_import_no_tracker(name):
    tree = ast.parse(Path(importlib.import_module(f"{PACKAGE}.{name}").__file__).read_text())
    imported = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    imported += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    assert not [module for module in imported if "jira" in module or "servicenow" in module]


async def _add_items(db) -> tuple[str, dict[str, WorkItem]]:
    project_id = (await db.execute(select(Project.id).where(Project.name == "acme-orders"))).scalar_one()
    items = {}
    for source_type, labels, sprint in (
        ("platform", ["Backend"], {"id": 7, "name": "Sprint 7"}),
        ("servicenow", ["ops"], {}),
        ("test_tracker", ["backend"], {"id": 8, "name": "Sprint 8", "all": [{"id": 7, "name": "Sprint 7"}]}),
    ):
        items[source_type] = WorkItem(
            project_id=project_id, source_type=source_type, source_instance="neutral-test",
            source_key=f"{source_type}-1", title=f"Item of {source_type}", labels_json=labels, sprint_json=sprint,
            fix_versions_json=["1.0"] if source_type == "platform" else [],
            source_url=None if source_type == "platform" else f"https://tracker.example.test/{source_type}-1",
        )
    db.add_all(items.values())
    await db.flush()
    return project_id, items


@pytest.mark.asyncio
async def test_native_and_external_items_share_list_and_filters(db):
    project_id, items = await _add_items(db)

    async def found(**filters) -> set[str]:
        page = await list_work_items(db, project_id=project_id, search="Item of", **filters)
        assert page["total"] == len(page["items"])
        return {row["source_type"] for row in page["items"]}

    assert await found() == set(items)
    assert await found(labels=["backend"]) == {"platform", "test_tracker"}
    assert await found(sprint_ids=["7"]) == {"platform", "test_tracker"}
    assert await found(sprint_names=["sprint 8"]) == {"test_tracker"}
    assert await found(fix_versions=["1.0"], labels=["backend"]) == {"platform"}


def _item(source_type: str = "platform", **values) -> WorkItem:
    return WorkItem(id="item-1", source_type=source_type, source_key="KEY-1", title="Item", **values)


def test_a_native_item_without_source_data_has_empty_details():
    for payload in (serialize_work_item(_item()), serialize_work_item_row(_item())):
        assert payload["source_type"] == "platform"
        assert payload["assignee_display"] is None
        assert payload["comments_total"] is None
        assert payload["sprint"] is None
        assert payload["board"] is None
        assert payload["status_mapping"] == {"source": None, "category": None}
    assert serialize_work_item(_item())["comments"] == []


def test_stored_details_are_read_the_same_for_any_source():
    stored = {
        "people": {"assignee": {"id": "a", "display": "Ann"}, "watchers": [{"id": "w", "display": "Wim"}]},
        "comments": [{"id": "1", "body": "Hello"}, "broken"], "comments_total": 3,
        "status_mapping": {"source": "configured", "category": "new"},
    }
    keys = ("assignee_display", "watchers_display", "comments", "comments_total", "status_mapping")
    shown = []
    for source_type in ("jira", "test_tracker"):
        payload = serialize_work_item(_item(source_type, source_fields_json=stored, watchers_json=["w", "x"]))
        shown.append({key: payload[key] for key in keys})
    assert shown[0] == shown[1] == {
        "assignee_display": "Ann",
        "watchers_display": [{"id": "w", "display": "Wim"}, {"id": "x", "display": None}],
        "comments": [{"id": "1", "body": "Hello"}], "comments_total": 3,
        "status_mapping": {"source": "configured", "category": "new"},
    }


def test_sync_previews_carry_a_neutral_field_beside_the_compatible_one():
    stored = {"mode": "execute", "will_mutate_jira": True, "effects": ["move"]}
    neutral = {"mode": "execute", "will_mutate_source": True, "effects": ["move"]}
    event = serialize_state_event(WorkItemStateEvent(id="event-1", jira_sync_preview_json=stored))
    preview = serialize_transition_preview({"valid": True, "jira_sync_preview": stored})
    for payload in (event, preview):
        assert payload["jira_sync_preview"] == stored
        assert payload["source_sync_preview"] == neutral
    assert serialize_transition_preview({})["source_sync_preview"] == {}


@pytest.mark.asyncio
async def test_lifecycle_links_name_the_source_neutrally(db):
    _project_id, items = await _add_items(db)
    native = (await get_work_item_lifecycle(db, items["platform"].id))["links"]
    assert (native["source_type"], native["source_url"], native["jira_url"]) == ("platform", None, None)
    tracked = (await get_work_item_lifecycle(db, items["test_tracker"].id))["links"]
    assert tracked["source_type"] == "test_tracker"
    assert tracked["source_url"] == tracked["jira_url"] == "https://tracker.example.test/test_tracker-1"


def test_jira_issue_filters_keep_their_matching():
    issue = {"key": "OCX-1", "fields": {"project": {"key": "OCX"}, "labels": ["Backend"],
                                         "components": [{"name": "API"}], "sprint": {"id": 7, "state": "active"}}}
    assert issue_matches_filters(issue, {"project_keys": ["ocx"], "labels_include": ["backend"], "sprint_ids": ["7"]})
    assert not issue_matches_filters(issue, {"labels_exclude": ["BACKEND"]})
    assert not issue_matches_filters(issue, {"components_include": ["UI"]})
