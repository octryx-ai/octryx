"""Ticket writes of a run belong to the installed provider: without one every path fails closed and says why."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.connector_packs.jira import workflow_tickets
from app.services.workflow_runs import failure
from app.services.workflow_runs.bugs import report
from app.services.workflow_runs.documentation import followup_exception
from app.services.workflow_runs.platform import dispatch
from app.services.workflow_runs.records import WorkflowRunError
from app.services.workflow_runs.teamwork import stories
from tests.support.provider_install_support import probe

_PROBE = """
import sys
from app.services.workflow_runs import failure
from app.services.workflow_runs.bugs import report
from app.services.workflow_runs.documentation import followup_exception
from app.services.workflow_runs.teamwork import stories
tickets = failure.ticket_provider()
result = {"provider": tickets and tickets.__name__,
          "loaded": sorted(name for name in sys.modules if name.startswith((
              "app.connector_packs.jira.workflow_tickets", "app.services.workflow_runs.platform.jira")))}
"""


def _run(**values):
    return SimpleNamespace(**{"id": "r", "title": "Totals", "ticket_key": "PAY-1", "work_item_id": None,
                              "current_node_id": "n", "status": "running", "context": {}, **values})


@pytest.fixture
def absent(monkeypatch):
    async def refuse(*_args, **_kwargs):
        raise AssertionError("an absent provider was reached")

    events: list[dict] = []
    for module in (failure, report, followup_exception, stories):
        monkeypatch.setattr(module, "ticket_provider", lambda: None)
    for module in (dispatch, stories):
        monkeypatch.setattr(module, "dispatch_tool", refuse)
    monkeypatch.setattr(failure, "record_event", lambda *_args, detail, **_kwargs: events.append(detail))
    return events


def test_only_an_installed_provider_supplies_the_ticket_writes():
    assert probe(_PROBE) == {"provider": None, "loaded": []}
    assert probe(_PROBE, "jira")["provider"] == "app.connector_packs.jira.workflow_tickets"


def test_the_stored_action_names_are_unchanged():
    assert (workflow_tickets.COMMENT_ACTION, workflow_tickets.CREATE_ACTION) == ("jira.comment", "jira.create_issue")


def test_a_documentation_follow_up_keeps_its_stored_slot():
    slot = workflow_tickets._documentation_slot
    first = {"purpose": "rejection", "decision_id": "d1", "summary_override": "One"}
    assert slot(first).startswith("jira.issue:documentation_follow_up:")
    assert slot(first) == slot({**first, "summary_override": "Two"}) != slot({**first, "decision_id": "d2"})


@pytest.mark.asyncio
async def test_a_failed_round_and_its_follow_up_are_recorded_as_not_done(absent):
    outcome = await failure._round_comment(None, _run(), "edge", "n")
    assert (outcome.state, outcome.failure_class) == (dispatch.FAILED, dispatch.CLASS_NOT_CONFIGURED)
    assert await failure.create_follow_up(None, _run(), reason="out_of_scope") is None
    assert [(event["kind"], event["result"], event["reason"]) for event in absent] == [
        ("round_comment", "failed", failure.NO_TICKET_PROVIDER),
        ("follow_up_issue", "failed", failure.NO_TICKET_PROVIDER)]
    with pytest.raises(WorkflowRunError, match="not installed"):
        await failure.follow_up_action(None, _run(), user=None)


@pytest.mark.asyncio
async def test_a_bug_report_notes_the_missing_provider(absent):
    assert not await report._has_ticket(None, _run())
    assert await report._ticket_comment(None, _run(), "fixed", "text") == failure.NO_TICKET_PROVIDER


@pytest.mark.asyncio
async def test_a_documentation_follow_up_is_neither_offered_created_nor_read(absent):
    assert "not installed" in (await followup_exception.followup_payload(None, _run()))["missing"]
    created = await followup_exception.followup_create(None, _run())
    read, route = await followup_exception.followup_readback(None, _run())
    assert {created.failure_class, read.failure_class} == {dispatch.CLASS_NOT_CONFIGURED}
    assert not created.ok and not read.ok and route == dispatch.FAILED


@pytest.mark.asyncio
async def test_no_story_is_created_and_an_open_one_stays_unsettled(absent, monkeypatch):
    epic = SimpleNamespace(source_key="PAY-1")
    outcome, item = await stories._tracker_story(None, _run(), epic, {"title": "A"}, "Story")
    monkeypatch.setattr(stories, "created_stories", lambda _run: {})
    monkeypatch.setattr(stories, "planned_stories", lambda _run: [])
    monkeypatch.setattr(stories, "open_stories", lambda _run: {"slot": {"state": "uncertain"}})
    blocked, created = await stories._adopt_earlier(None, _run(), epic, [], [_run()], [], "Story")
    assert (outcome.failure_class, blocked.failure_class) == (dispatch.CLASS_NOT_CONFIGURED,) * 2
    assert item is None and created == {}


async def test_uninstalled_ticket_provider_exposes_no_confirmation(monkeypatch):
    from app.services.workflow_runs.platform import write_confirmation as confirmation

    monkeypatch.setattr(confirmation, "provider_modules", lambda _, **kwargs: {})
    pending = {"state": "uncertain", "ref": "pending"}
    run = _run(context={"external_writes": {"jira.issue:ticket": pending}})
    assert await confirmation.confirmation_actions(None, run) == []
    assert run.context["external_writes"]["jira.issue:ticket"] == pending
