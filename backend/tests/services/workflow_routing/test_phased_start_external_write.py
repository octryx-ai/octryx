"""A phased start sends its Jira issue at most once: over lost answers, interruptions, crashes and parallel retries."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select

from app.db import core as db_core
from app.models import Message, User, UserProject
from app.models import Session as ChatSession
from app.services.session.approval_decision import decide_session_approval
from app.services.workflow_routing import phased_start_run
from app.services.workflow_routing.phased_start import update_proposal
from app.services.workflow_routing.proposal_approval import decide_workflow_proposal_approval
from app.services.workflow_routing.proposal_decision import DECISIONS_METADATA_KEY
from app.tools import registry
from tests.chat_phased_workflow_start_support import _answer, _items, _record, _send, _workspace, fakes  # noqa: F401
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow_routing.test_phased_start_write_lock import _writer_lock_error

pytestmark = [pytest.mark.workflow_proposals, pytest.mark.usefixtures("scripted_pool"), pytest.mark.committed_db]

# What the registry answers when the tool raised: the request may have reached Jira.
LOST = {"error": "Tool execution failed: ReadTimeout", "tool_execution": {"reason": "tool_exception"}}
REFUSED = {"error": "Project 'CHEF' is not in the allowed list: ['OCX']"}


async def _held(client, db, auth_headers) -> tuple[str, str, str]:
    project_id = await _workspace(db)
    session_id = await _send(client, auth_headers, project_id=project_id)
    return project_id, session_id, (await _record(db, session_id))["proposal_id"]


def _item_step_fails_once(monkeypatch) -> None:
    original, failed = phased_start_run._new_item, []

    async def new_item(*args):
        if not failed:
            failed.append(True)
            raise HTTPException(status_code=409, detail="Try later")
        return await original(*args)

    monkeypatch.setattr(phased_start_run, "_new_item", new_item)


def _during_jira_call(monkeypatch, action) -> None:
    original = registry.execute_tool_with_plugins

    async def tool(tool_name, params, context):
        result = await original(tool_name, params, context)
        await action()
        return result

    monkeypatch.setattr("app.tools.registry.execute_tool_with_plugins", tool)


async def _decide(db, session_id: str, proposal_id: str) -> str:
    user_id = (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()
    async with db_core.async_session_factory() as own:
        return (await decide_workflow_proposal_approval(
            own, session_id=session_id, user_id=user_id, proposal_id=proposal_id, answer="apply",
            decide_session_approval=decide_session_approval)).outcome


async def _set_started(db, session_id: str, proposal_id: str, started: dict) -> None:
    db.expire_all()
    session = await db.get(ChatSession, session_id)
    session.metadata_ = {**session.metadata_, DECISIONS_METADATA_KEY: {proposal_id: "apply"}}
    update_proposal(session, started=started)
    await db.commit()


async def test_the_jira_call_holds_no_write_lock_and_its_marker_is_stored_before_it(
        client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    fakes("spec-writing")
    _project_id, session_id, proposal_id = await _held(client, db, auth_headers)
    seen: list = []

    async def look():
        seen.append(_writer_lock_error())
        async with db_core.async_session_factory() as other:
            seen.append((await _record(other, session_id))["started"]["jira"])

    _during_jira_call(monkeypatch, look)
    assert (await _answer(client, auth_headers, session_id, proposal_id, "apply")).status_code == 200
    assert seen == [None, {"state": "dispatching"}]
    started = (await _record(db, session_id))["started"]
    assert started["jira"]["key"] == "CHEF-7" and started["run_id"] and "attempt" not in started


@pytest.mark.parametrize("answer", [LOST, {"status": "created"}, {"error": "withheld", "content_policy": {}}])
async def test_an_unconfirmed_issue_is_never_sent_again(client, db, auth_headers, fakes, monkeypatch, answer):  # noqa: F811
    state = fakes("spec-writing")
    state["jira"] = answer
    _item_step_fails_once(monkeypatch)
    project_id, session_id, proposal_id = await _held(client, db, auth_headers)

    await _answer(client, auth_headers, session_id, proposal_id, "apply")
    assert (await _record(db, session_id))["started"]["jira"]["state"] == "uncertain"
    await _answer(client, auth_headers, session_id, proposal_id, "apply")

    assert len(state["jira_calls"]) == 1 and len(state["started"]) == 1
    assert [item.source_type for item in await _items(db, project_id)] == ["platform"]
    posted = (await db.execute(select(Message.content).where(
        Message.session_id == session_id, Message.model == "workflow-start"))).scalars().all()
    assert all("may have been created" in text for text in posted) and len(posted) == 2


async def test_a_refused_issue_is_sent_again_by_the_retry(client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    state = fakes("spec-writing")
    state["jira"] = REFUSED
    _item_step_fails_once(monkeypatch)
    project_id, session_id, proposal_id = await _held(client, db, auth_headers)

    await _answer(client, auth_headers, session_id, proposal_id, "apply")
    state["jira"] = {"ticket_id": "CHEF-8", "id": "10008"}
    await _answer(client, auth_headers, session_id, proposal_id, "apply")
    assert len(state["jira_calls"]) == 2
    assert [item.source_key for item in await _items(db, project_id)] == ["CHEF-8"]


async def test_an_interrupted_call_is_recorded_and_the_retry_does_not_repeat_it(
        client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    state = fakes("spec-writing")
    _project_id, session_id, proposal_id = await _held(client, db, auth_headers)

    async def cancelled():
        raise asyncio.CancelledError

    _during_jira_call(monkeypatch, cancelled)
    with pytest.raises(asyncio.CancelledError):
        await _decide(db, session_id, proposal_id)
    started = (await _record(db, session_id))["started"]
    assert started["jira"]["state"] == "uncertain" and "interrupted" in started["error"]

    assert await _decide(db, session_id, proposal_id) == "started"
    assert len(state["jira_calls"]) == 1 and len(state["started"]) == 1


async def test_parallel_retries_make_one_issue_and_one_run(client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    state = fakes("spec-writing")
    state["jira"] = REFUSED
    _item_step_fails_once(monkeypatch)
    project_id, session_id, proposal_id = await _held(client, db, auth_headers)
    await _answer(client, auth_headers, session_id, proposal_id, "apply")
    state["jira"] = {"ticket_id": "CHEF-8", "id": "10008"}
    state["jira_calls"].clear()

    async def slow():
        await asyncio.sleep(0.5)

    _during_jira_call(monkeypatch, slow)
    outcomes = await asyncio.gather(_decide(db, session_id, proposal_id), _decide(db, session_id, proposal_id))
    assert sorted(outcomes) == ["already_decided", "started"]
    assert len(state["jira_calls"]) == 1 and len(state["started"]) == 1
    assert len(await _items(db, project_id)) == 1


async def test_a_start_whose_process_died_during_the_call_is_taken_over_without_a_second_issue(
        client, db, auth_headers, fakes):  # noqa: F811
    state = fakes("spec-writing")
    _project_id, session_id, proposal_id = await _held(client, db, auth_headers)
    await _set_started(db, session_id, proposal_id, {
        "attempt": {"process_id": str(uuid.uuid4()), "step": "prepare"}, "jira": {"state": "dispatching"}})

    assert await _decide(db, session_id, proposal_id) == "started"
    assert state["jira_calls"] == [] and len(state["started"]) == 1
    assert (await _record(db, session_id))["started"]["jira"]["state"] == "uncertain"


async def test_a_run_start_that_may_have_happened_is_not_repeated(client, db, auth_headers, fakes):  # noqa: F811
    state = fakes("spec-writing")
    _project_id, session_id, proposal_id = await _held(client, db, auth_headers)
    await _set_started(db, session_id, proposal_id, {"attempt": {"process_id": str(uuid.uuid4()), "step": "run"}})

    for _ in range(2):
        assert await _decide(db, session_id, proposal_id) == "already_decided"
        started = (await _record(db, session_id))["started"]
        assert (started["state"], started["reason"]) == ("needs_clarification", "run_start_unconfirmed")
    assert state["jira_calls"] == [] and state["started"] == []


async def test_a_person_who_left_the_workspace_writes_nothing_to_jira(
        client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    state = fakes("spec-writing")
    state["jira"] = REFUSED
    _item_step_fails_once(monkeypatch)
    project_id, session_id, proposal_id = await _held(client, db, auth_headers)
    await _answer(client, auth_headers, session_id, proposal_id, "apply")
    state["jira_calls"].clear()
    await db.execute(delete(UserProject).where(UserProject.project_id == project_id))
    await db.commit()

    await _decide(db, session_id, proposal_id)
    assert state["jira_calls"] == [] and state["started"] == []
    assert "not allowed" in (await _record(db, session_id))["started"]["jira"]["error"]


async def test_unconfirmed_call_hides_transport_details(client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    fakes("spec-writing")
    _, session_id, proposal_id = await _held(client, db, auth_headers)

    async def lost_reply():
        raise TimeoutError("private transport details")

    _during_jira_call(monkeypatch, lost_reply)
    await _answer(client, auth_headers, session_id, proposal_id, "apply")
    receipt = (await _record(db, session_id))["started"]["jira"]
    assert receipt["state"] == "uncertain"
    assert "private transport details" not in str(receipt)
