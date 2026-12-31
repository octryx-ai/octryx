"""Stored Work names stay as they are; former API names exist only with the provider that contributes them."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.models import (
    WorkChangePlan,
    WorkChangePlanDecision,
    WorkItemStateEvent,
    WorkPullRequest,
    WorkRepositoryProfile,
)
from app.services.secure_work.public_aliases import given, public_reason
from app.services.secure_work.serializers import (
    serialize_pull_request,
    serialize_repository_profile,
    serialize_state_event,
)
from app.services.secure_work.work_item_details import applied_preview
from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(("model", "neutral", "column"), [
    (WorkItemStateEvent, "source_sync_preview_json", "jira_sync_preview_json"),
    (WorkChangePlan, "source_sync_preview_json", "jira_sync_preview_json"),
    (WorkChangePlanDecision, "source_sync_preview_json", "jira_sync_preview_json"),
    (WorkRepositoryProfile, "source_project_keys_json", "jira_project_keys_json"),
    (WorkPullRequest, "linked_item_keys_json", "linked_jira_keys_json"),
])
def test_the_column_keeps_its_name_and_both_attributes_reach_it(model, neutral, column):
    assert column in model.__table__.c and neutral not in model.__table__.c
    assert getattr(model(**{column: ["A"]}), neutral) == ["A"]
    assert getattr(model(**{neutral: ["B"]}), column) == ["B"]


def test_installed_provider_keeps_its_wire_names():
    stored = {"mode": "dry_run", "will_mutate_jira": True}
    event = serialize_state_event(WorkItemStateEvent(source_sync_preview_json=stored))
    assert event["jira_sync_preview"] == stored
    assert event["source_sync_preview"] == {"mode": "dry_run", "will_mutate_source": True}
    profile = serialize_repository_profile(WorkRepositoryProfile(source_project_keys_json=["OPS"]))
    assert profile["jira_project_keys"] == profile["source_project_keys"] == ["OPS"]
    pull_request = serialize_pull_request(WorkPullRequest(linked_item_keys_json=["OPS-1"]))
    assert pull_request["linked_jira_keys"] == pull_request["linked_item_keys"] == ["OPS-1"]
    assert public_reason("source_write_back_unsupported") == "not_a_jira_item"
    assert public_reason("source_changed_since_sync") == "jira_changed_since_sync"
    assert public_reason("no_workflow") == "no_workflow" and public_reason(None) is None


def test_a_request_may_use_either_name_and_the_neutral_one_wins():
    assert given({"jira_project_keys": ["OLD"]}, "source_project_keys", "PROJECT_KEYS_ALIAS") == ["OLD"]
    both = {"jira_project_keys": ["OLD"], "source_project_keys": ["NEW"]}
    assert given(both, "source_project_keys", "PROJECT_KEYS_ALIAS") == ["NEW"]
    assert given({**both, "source_project_keys": []}, "source_project_keys", "PROJECT_KEYS_ALIAS") == []


@pytest.mark.parametrize("serialized", [
    {"jira_sync_preview": {"will_mutate_jira": True, "execution": {"executed": True}}},
    {"source_sync_preview": {"will_mutate_source": True, "execution": {"executed": True}}},
])
def test_the_applied_preview_is_read_with_and_without_the_alias(serialized):
    assert applied_preview(serialized) == {"will_mutate_jira": True, "execution": {"executed": True}}


_ABSENT = """
import app.connector_registry as registry
registry.PACKS = "absent"
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()
import app.connector_packs as host
host.__path__ = []
import json
from types import SimpleNamespace
from app.models import WorkItem, WorkItemStateEvent, WorkPullRequest, WorkRepositoryProfile
from app.services.secure_work.public_aliases import aliased, given, public_reason
from app.services.secure_work.serializers import (
    serialize_pull_request, serialize_repository_profile, serialize_state_event, serialize_transition_preview)
from app.services.secure_work.transition_draft import build_transition_preview
from app.services.secure_work.work_item_close import _result

stored = {"mode": "dry_run", "will_mutate_jira": True}
item = WorkItem(id="i1", source_type="tracker", source_key="A-1", work_state="intake")
workflow = SimpleNamespace(id="w1", states_json=[], mappings_json={}, sync_policy_json={})
draft = build_transition_preview(work_item=item, workflow=workflow,
                                 payload={"to_state": "done", "source_updated_at": "2026-01-01T00:00:00Z"})
event = serialize_state_event(WorkItemStateEvent(source_sync_preview_json=stored))
profile = serialize_repository_profile(WorkRepositoryProfile(source_project_keys_json=["OPS"], provider="git"))
pull_request = serialize_pull_request(WorkPullRequest(linked_item_keys_json=["OPS-1"], provider="git"))
closed = _result(item, mode="local_only", reason="source_write_back_unsupported", event=None)

assert event["source_sync_preview"]["will_mutate_source"] is True
assert (profile["source_project_keys"], pull_request["linked_item_keys"]) == (["OPS"], ["OPS-1"])
assert closed["write_back"]["reason"] == closed["write_back_code"] == "source_write_back_unsupported"
assert public_reason("source_changed_since_sync") == "source_changed_since_sync"
assert aliased("LINK_ALIAS", "x") == {}
assert given({"jira_project_keys": ["OLD"]}, "source_project_keys", "PROJECT_KEYS_ALIAS") is None
public = json.dumps([event, profile, pull_request, closed, serialize_transition_preview(draft)])
assert "jira" not in public.lower(), public
"""


def test_without_the_provider_no_former_name_is_accepted_or_returned(tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/absent.db"}
    result = run_python_probe(_ABSENT, cwd=BACKEND, env=env)
    assert result.returncode == 0, result.stderr
