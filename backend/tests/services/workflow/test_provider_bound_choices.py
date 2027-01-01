"""Workflow choices follow the installed providers: nothing of an absent one is offered, requested or observed."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.workflow_routing import phased_start_jira
from app.services.workflow_runs import watch, watch_events
from app.services.workflow_runs.platform import availability, ci, deploy, jira_status
from app.services.workflow_runs.teamwork import stories
from tests.fresh_interpreter_support import run_python_probe

_BACKEND = Path(__file__).resolve().parents[3]
_PROBE = """
import json, sys
import app.connector_registry as registry
keep = set(json.loads(sys.argv[1]))
candidates = registry._candidates
registry._candidates = lambda: (row for row in candidates() if row[0] in keep)
registry.providers.cache_clear()
import app.main
from app.services.workflow_runs import designer_catalog, watch_events
from app.services.workflow_runs.graph import PhasedGraph, PhasedNode
from app.services.workflow_runs.graph_node_rules import _node_errors

def codes(kind, config):
    return [item["code"] for item in _node_errors(PhasedNode("n", kind, "N", config), PhasedGraph({}, []))]

merged = {"object_kind": "merge_request", "project": {"path_with_namespace": "acme/shop"},
          "object_attributes": {"action": "merge", "iid": 4}}
build = {"name": "deploy", "build": {"phase": "COMPLETED", "status": "SUCCESS"}}
print("PROBE" + json.dumps({
    "actions": {item["key"]: item["label"] for item in designer_catalog._platform_actions()},
    "conditions": designer_catalog._watch_conditions(),
    "ticket_watch": codes("watch", {"conditions": ["jira.status"], "params": {"work_state": "done"}}),
    "ticket_action": codes("platform_action", {"action": "jira.comment", "params": {"text_from": "findings"}}),
    "push_action": codes("platform_action", {"action": "scm.push"}),
    "merge_request": watch_events.scm_event(merged, {}) is not None,
    "build": watch_events.ci_event(build, {}) is not None,
}))
"""
_PR = {"pr.approved", "pr.declined", "pr.merged", "ci.absent"}
_CI = {"ci.failed", "ci.succeeded"}
_PROVIDER_DOMAINS = ("jira.", "scm.", "ci.", "deploy.", "pr_review.", "documentation.")


def _install(tmp_path: Path, *keys: str) -> dict:
    done = run_python_probe(_PROBE, json.dumps(keys), cwd=_BACKEND, env={
        **os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"})
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(row for row in done.stdout.splitlines() if row.startswith("PROBE"))
    return json.loads(line.removeprefix("PROBE"))


def test_without_providers_only_core_choices_are_offered(tmp_path):
    found = _install(tmp_path)
    assert [key for key in found["actions"] if key.startswith(_PROVIDER_DOMAINS)] == []
    assert {"compose.brief", "source.list", "workspace.prepare"} <= set(found["actions"])
    assert found["conditions"] == ["approval.decided"]
    assert found["ticket_watch"] == ["watch_conditions"]
    assert found["ticket_action"] == ["unknown_platform_action"]
    assert found["push_action"] == [], "a stored definition with a generic step stays valid"
    assert not found["merge_request"] and not found["build"]


@pytest.mark.parametrize(("keys", "offered", "withheld", "conditions"), [
    (("jira",), {"jira.comment", "jira.create_issue", "jira.transition"}, {"scm.push", "ci.status"}, {"jira.status"}),
    (("gitlab",), {"scm.push", "scm.open_pr", "ci.status"}, {"scm.comment", "deploy.run", "jira.comment"}, _PR | _CI),
    (("jenkins",), {"deploy.run", "ci.status"}, {"scm.push"}, _CI),
    (("confluence",), {"documentation.publish_spec"}, {"documentation.followup_create", "scm.push"}, set()),
    (("confluence", "jira"), {"documentation.followup_create", "jira.comment"}, {"scm.push"}, {"jira.status"}),
])
def test_a_selective_install_offers_exactly_its_own_choices(tmp_path, keys, offered, withheld, conditions):
    found = _install(tmp_path, *keys)
    assert offered <= set(found["actions"]) and not withheld & set(found["actions"])
    assert set(found["conditions"]) == {"approval.decided", *conditions}
    assert found["merge_request"] is ("gitlab" in keys) and found["build"] is ("jenkins" in keys)
    assert found["ticket_watch"] == ([] if "jira" in keys else ["watch_conditions"])
    if "jira" in keys:
        assert found["actions"]["jira.comment"] == "Comment on the Jira issue"
        assert found["ticket_action"] == []


@pytest.fixture
def no_providers(monkeypatch):
    for module in (availability, phased_start_jira):
        monkeypatch.setattr(module, "providers", dict)


async def _refuse(*_args, **_kwargs):
    raise AssertionError("an absent provider was reached")


@pytest.mark.asyncio
async def test_the_chat_start_neither_reads_nor_writes_an_absent_tracker(no_providers, monkeypatch):
    session = SimpleNamespace(id="s", project_id="p", user_id="u")
    monkeypatch.setattr(phased_start_jira, "_chat_context", _refuse)
    item = {"mode": "new", "type_label": "Epic", "title": "Pantry", "description": ""}
    assert await phased_start_jira.jira_scope(None, project_id="p", named_project="CHEF", definition={},
                                              item=item) is None
    assert await phased_start_jira.workspace_jira_projects(None, "p") == set()
    assert await phased_start_jira.read_jira_issue(None, session=session, key="CHEF-1") is None
    progress: dict = {}
    answer = await phased_start_jira.create_jira_issue(
        None, session=session, owner_id="u", jira={"project_key": "CHEF"}, description="", approval_id=None,
        user_message_id="", progress=progress)
    assert answer == {"error": phased_start_jira.NOT_INSTALLED} and progress == {}


@pytest.mark.asyncio
async def test_linking_an_unknown_ticket_keeps_the_access_check_first(no_providers, monkeypatch):
    allowed: list[str] = []

    async def projects(_user_id, _db):
        return allowed

    monkeypatch.setattr("app.services.workspace_access.memberships.get_user_project_ids", projects)
    call = {"user": SimpleNamespace(id="u"), "project_id": "p", "item": {}, "jira": {}}
    with pytest.raises(HTTPException) as outside:
        await phased_start_jira.jira_work_item(None, **call)
    allowed.append("p")
    with pytest.raises(HTTPException) as absent:
        await phased_start_jira.jira_work_item(None, **call)
    assert (outside.value.status_code, absent.value.status_code) == (403, 409)


@pytest.mark.asyncio
async def test_ci_deploy_and_ticket_changes_reach_no_absent_provider(no_providers, monkeypatch):
    monkeypatch.setattr(ci, "dispatch_tool", _refuse)
    monkeypatch.setattr(watch, "deliver_event", _refuse)
    run = SimpleNamespace(repository="github:acme/shop", branch="feature/x", context={}, project_id="p")
    result = await ci.read_ci_status(None, run, {})
    assert (result.state, result.reason) == ("unknown", "the run's repository provider is not installed")
    assert await deploy.jenkins_client(None, run) is None
    assert (await ci.read_ci_status(None, run, {"job": "deploy"})).state == "unknown"
    assert await jira_status.deliver_jira_change(None, {"key": "PAY-1", "status": "Done"}, project_id="p") == []
    assert watch_events.scm_event({"eventKey": "pr:merged", "pullRequest": {"id": 1}}, {}) is None


@pytest.mark.asyncio
async def test_a_tracker_epic_is_not_split_without_its_provider(no_providers, monkeypatch):
    epic = SimpleNamespace(issue_type="Epic", project_id="p", source_type="jira", source_key="PAY-1")
    run = SimpleNamespace(work_item_id="w", project_id="p", context={})

    async def nothing(*_args):
        return []

    async def get(_model, _key):
        return epic

    monkeypatch.setattr(stories, "epic_children", nothing)
    monkeypatch.setattr(stories, "interrupted_splits", nothing)
    monkeypatch.setattr(stories, "planned_stories", lambda _run: [{"title": "Pay by card"}])
    monkeypatch.setattr(stories, "dispatch_tool", _refuse)
    outcome = await stories.create_stories(SimpleNamespace(get=get), run, {})
    assert not outcome.ok and outcome.failure_class == "not_configured"
    assert run.context == {}, "nothing is recorded for a split that never started"
