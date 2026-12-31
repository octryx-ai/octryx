"""Each provider package states its own workflow rules; without it the core knows none of them."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.workflow_runs import watch
from app.services.workflow_runs.graph import WATCH_CONDITIONS
from app.services.workflow_runs.platform import availability
from app.services.workflow_runs.watch_events import WatchEvent
from app.services.workflow_runs.watch_matching import matches
from app.services.workflow_runs.watch_rules import validate_watch

CONFIG = {"jira_project_key": " OPS ", "repository": "github:acme/pay"}
EVENT = WatchEvent("jira.status", ticket_key="PAY-1", work_state="review")
TARGET = {"ticket_key": "pay-1", "work_state": "Review"}


@pytest.fixture
def no_providers(monkeypatch):
    monkeypatch.setattr(availability, "providers", dict)


def _run(**values):
    return SimpleNamespace(**{"pull_request": None, "work_item_id": "w", "current_node_id": "n", **values})


def _poll_db(monkeypatch, work_state):
    node = SimpleNamespace(config={"conditions": ["jira.status"], "params": {"work_state": "review"}})

    async def graph(_db, _run):
        return SimpleNamespace(nodes={"n": node})

    async def get(_model, _key):
        return SimpleNamespace(work_state=work_state)

    monkeypatch.setattr(watch, "graph_for_run", graph)
    return SimpleNamespace(get=get)


def test_installed_packages_state_their_capabilities_and_conditions():
    for capability in (availability.TICKETS, availability.PAGES, availability.BUILD_SERVER, availability.PR_COMMENTS):
        assert availability.capability_installed(capability)
    assert availability.provider_conditions() == {"jira.status": "work_state"}
    assert "jira.status" not in WATCH_CONDITIONS and availability.condition_available("jira.status")
    assert not availability.condition_available("other.status")


def test_an_action_run_and_its_follow_ups_carry_the_project_key():
    assert availability.provider_run_context(CONFIG) == {"jira_project_key": "OPS"}
    assert availability.provider_run_context({}) == {"jira_project_key": None}
    stored = {"jira_project_key": "OPS", "head_sha": "abc"}
    assert availability.inherited_run_context(stored) == {"jira_project_key": "OPS"}
    assert availability.inherited_run_context(None) == {}


def test_a_ticket_event_matches_only_its_own_issue_and_state():
    assert matches(EVENT, TARGET)
    assert not matches(EVENT, {**TARGET, "ticket_key": "PAY-2"})
    assert not matches(EVENT, {**TARGET, "work_state": "done"})


def test_a_status_watch_needs_its_work_state():
    node = SimpleNamespace(id="w", config={"conditions": ["jira.status"], "params": {}})
    assert validate_watch(node, None) == [
        {"code": "watch_work_state", "message": "Watch 'w' needs the Work state jira.status waits for."}]
    node.config["params"] = {"work_state": "review"}
    assert validate_watch(node, None) == []


@pytest.mark.asyncio
async def test_the_poll_observes_the_stored_work_state(monkeypatch):
    assert await watch._poll_run(_poll_db(monkeypatch, "review"), _run()) == ("jira.status", None)
    assert await watch._poll_run(_poll_db(monkeypatch, "open"), _run()) == (None, None)
    assert await watch._poll_run(_poll_db(monkeypatch, "review"), _run(work_item_id=None)) == (None, None)


@pytest.mark.asyncio
async def test_without_providers_a_stored_watch_moves_nothing(no_providers, monkeypatch):
    assert availability.provider_conditions() == {} and not availability.condition_available("jira.status")
    assert availability.provider_run_context(CONFIG) == {}
    assert availability.inherited_run_context({"jira_project_key": "OPS"}) == {}
    assert not matches(EVENT, TARGET)
    assert await watch._poll_run(_poll_db(monkeypatch, "review"), _run()) == (None, None)
