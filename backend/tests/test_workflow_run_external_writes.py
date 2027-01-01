"""The shared write layer: an open write of any target blocks its step in every run of the same work until settled."""

from __future__ import annotations

import asyncio

import pytest

from app.services.workflow_runs import platform_actions
from app.services.workflow_runs.actions import available_actions, perform_action
from app.services.workflow_runs.octryx import actions as octryx_actions
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.platform.dispatch import read_outcome
from app.services.workflow_runs.records import WorkflowRunError
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_jira_write_recovery import LOST, _ready, age_writes
from tests.test_workflow_run_platform_actions import _definition, _run

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
APPLIED, NOT_APPLIED = "confirm_write_applied", "confirm_write_not_applied"
COMMENT, STEP = "scm_comment:42:review", "tool_step:notify"


class Target:

    def __init__(self, *answers, found=None):
        self.answers, self.found = list(answers), found
        self.sent: list[str] = []
        self.asked: list[str] = []

    async def send(self, ref):
        self.sent.append(ref)
        answer = self.answers.pop(0) if self.answers else {"status": "ok"}
        if isinstance(answer, BaseException):
            raise answer
        return read_outcome(answer)

    async def lookup(self, ref):
        self.asked.append(ref)
        return self.found

    async def write(self, db, run, slot=STEP):
        return await external_writes.send_once(db, run, slot=slot, send=self.send, lookup=self.lookup)


async def _uncertain(db, target, slot=STEP, run=None):
    run = run or await _ready(db)
    outcome = await target.write(db, run, slot)
    assert outcome.result["code"] == external_writes.UNCERTAIN_CODE
    return run


async def _again(db, first):
    first.status = "completed"
    again = await _run(db, _definition("jira.transition", {"work_state": "review"}),
                       work_item_id=first.work_item_id)
    again.workflow_key = first.workflow_key
    await db.flush()
    return again


def _ref(run):
    return next(iter(external_writes.writes(run).values()))["ref"]


def _states(run):
    return [intent["state"] for intent in external_writes.writes(run).values()]


@pytest.mark.parametrize("answer", [
    LOST, {"error": "Bad gateway", "status_code": 502}, {"success": False, "content": []},
    {"error": "no answer", "tool_execution": {"category": "provider_failure", "reason": "mcp_tool_timeout"}},
])
async def test_an_unclear_answer_is_never_sent_again(db, answer):
    target = Target(answer)
    run = await _uncertain(db, target)
    assert (await target.write(db, run)).result["code"] == external_writes.UNCERTAIN_CODE
    assert (len(target.sent), _states(run)) == (1, ["uncertain"])


@pytest.mark.parametrize("found", [None, {}])
async def test_a_new_run_never_repeats_an_open_write(db, found):
    target = Target(LOST, found=found)
    first = await _uncertain(db, target)
    again = await _again(db, first)
    outcome = await target.write(db, again)
    assert outcome.result["code"] == external_writes.UNCERTAIN_CODE and _ref(first) in outcome.reason
    assert (len(target.sent), external_writes.writes(again), _states(first)) == (1, {}, ["uncertain"])


async def test_a_crash_after_the_send_blocks_a_new_run(db):
    target = Target(asyncio.CancelledError())
    first = await _ready(db)
    with pytest.raises(asyncio.CancelledError):
        await target.write(db, first)
    await db.rollback()
    await db.refresh(first)
    again = await _again(db, first)
    assert (await target.write(db, again)).result["code"] == external_writes.UNCERTAIN_CODE
    assert len(target.sent) == 1


async def test_a_new_run_takes_over_the_open_write_it_finds_once(db):
    target = Target(LOST, found={"comment_id": "7"})
    first = await _uncertain(db, target, COMMENT)
    again = await _again(db, first)
    outcome = await target.write(db, again, COMMENT)
    assert (outcome.ok, outcome.result["comment_id"], len(target.sent)) == (True, "7", 1)
    assert (_states(first), external_writes.writes(again)) == (["delivered"], {})
    third = await _again(db, again)
    assert (await target.write(db, third, COMMENT)).ok and len(target.sent) == 2  # settled: no longer in the way


async def test_an_earlier_success_does_not_suppress_the_new_runs_write(db):
    target = Target()
    first = await _ready(db)
    assert (await target.write(db, first)).ok
    assert _states(first) == [] or _states(first) == ["delivered"]
    assert (await target.write(db, await _again(db, first))).ok
    assert (len(target.sent), target.asked) == (2, [])


@pytest.mark.parametrize("change", ["slot", "workflow", "workspace", "item"])
async def test_only_the_same_step_of_the_same_work_blocks(db, change):
    from tests.agent_definition_revision_fixtures import make_project

    target = Target(LOST)
    first = await _uncertain(db, target)
    again = await _again(db, first)
    if change == "workflow":
        again.workflow_key = "another"
    elif change == "workspace":
        again.project_id = (await make_project(db)).id
    elif change == "item":
        again.work_item_id = (await _ready(db)).work_item_id
    await db.commit()
    assert (await target.write(db, again, "tool_step:other" if change == "slot" else STEP)).ok
    assert len(target.sent) == 2


async def _confirm(db, run, action, reason):
    await perform_action(db, run, user=await admin_user(db), body={"action": action, "reason": reason})


@pytest.mark.parametrize(("slot", "label"), [(COMMENT, "The pull request has the comment"),
                                             (STEP, "The target system has the change")])
async def test_a_person_settles_a_write_of_any_target(db, slot, label):
    target = Target(LOST, LOST)
    run = await _uncertain(db, target, slot)
    run.status = "running"
    offered = {item["key"]: item for item in await available_actions(db, run, access="write",
                                                                    user=await admin_user(db))}
    assert offered[APPLIED]["label"] == label and "Jira" not in offered[NOT_APPLIED]["label"]
    with pytest.raises(WorkflowRunError) as refused:
        await _confirm(db, run, NOT_APPLIED, _ref(run))
    assert refused.value.code == "evidence_required" and "Jira" not in str(refused.value)
    await _confirm(db, run, NOT_APPLIED, f"{_ref(run)} looked at the target")
    await _uncertain(db, target, slot, run)
    assert target.sent[0] == target.sent[1]
    await _confirm(db, run, APPLIED, f"{_ref(run)} it is there")
    [intent] = external_writes.writes(run).values()
    assert intent["receipt"] == {"status": "confirmed"}
    assert (await target.write(db, run, slot)).ok and len(target.sent) == 2


@pytest.mark.parametrize(("action", "sends"), [(APPLIED, 1), (NOT_APPLIED, 2)])
async def test_a_new_run_settles_the_open_write_of_an_ended_one(db, action, sends):
    target = Target(LOST)
    first = await _uncertain(db, target)
    age_writes(first)
    again = await _again(db, first)
    again.status = "running"
    assert not (await target.write(db, again)).ok
    await _confirm(db, again, action, f"{_ref(first)} looked at the target")
    assert (await target.write(db, again)).ok and len(target.sent) == sends
    third = await _again(db, again)
    assert (await target.write(db, third)).ok and len(target.sent) == sends + 1


async def test_asking_again_for_an_uncertain_action_looks_it_up(db, monkeypatch):
    target = Target(LOST)
    run = await _ready(db)
    run.status = "running"
    await db.flush()

    async def contract(*_args, **_kwargs):
        return {"phase": {"capability_class": "deliver", "title": "Deliver"}}

    async def typed(db, run, _key, _params):
        outcome = await target.write(db, run, COMMENT)
        return outcome, "succeeded" if outcome.ok else "failed"

    monkeypatch.setattr(octryx_actions, "run_contract", contract)
    monkeypatch.setattr(platform_actions, "typed_action", typed)

    async def ask():
        return await octryx_actions.request_action(db, run, action="jira.comment", params={"text_from": "findings"})

    first = await ask()
    assert (first["state"], first["result"]["code"]) == ("failed", external_writes.UNCERTAIN_CODE)
    assert not [key for key in run.context["action_ledger"] if key.startswith("request:")]
    target.found = {"comment_id": "7"}
    second = await ask()
    assert (second["state"], second["result"]["comment_id"], len(target.sent)) == ("succeeded", "7", 1)
    assert (await ask())["replayed"] and len(target.asked) == 1


async def test_a_stored_uncertain_answer_is_not_replayed(db, monkeypatch):
    answer = {"state": "failed", "result": {"code": external_writes.UNCERTAIN_CODE}}
    assert not octryx_actions.is_final(answer)
    assert octryx_actions.is_final({"state": "failed", "result": {"status_code": 400}})
