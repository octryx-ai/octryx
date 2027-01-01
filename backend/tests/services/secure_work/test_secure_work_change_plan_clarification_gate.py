"""Contract: a Change Plan that needs clarification or has open questions is never approved, whichever caller decides;
its resolved successor is."""

from __future__ import annotations

import json

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.models import WorkChangePlan, WorkChangePlanDecision
from app.services.mcp_work_access import build_work_grant_scope
from app.services.secure_work.agent_actions.handlers import change_plan_decide
from app.services.secure_work.plans.change_plans import decide_change_plan
from app.services.workflow_runs.actions import perform_action
from app.services.workflow_runs.binding import run_turn_resolution
from app.services.workflow_runs.phase_outputs import submit_output
from app.services.workflow_runs.records import WorkflowRunError
from tests.phased_workflow_fixtures import phase_turn
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.secure_work_plan_clarification_answers_support import (
    QUESTIONS,
    _admin,
    _answer,
    _answers,
    _item,
    _plan,
    _rows,
)
from tests.test_workflow_run_hitl import CRITERIA, _start, contract_definition, drafted_plan

ALL_ANSWERED = _answers((0, "Staging only."), (1, "The platform team."), (2, "No."))


async def _decision_count(db, plan) -> int:
    return (
        await db.execute(
            select(func.count(WorkChangePlanDecision.id)).where(WorkChangePlanDecision.change_plan_id == plan.id)
        )
    ).scalar_one()


async def _approve(db, plan_id, actor, **payload):
    return await decide_change_plan(
        db, change_plan_id=plan_id, current_user=actor, payload={"action": "approve", **payload}
    )


@pytest.mark.parametrize(
    ("status", "questions", "remedy"),
    [
        ("needs_clarification", QUESTIONS, "Answer them or generate a revised Change Plan"),
        ("ready_for_review", QUESTIONS[:1], "Answer them or generate a revised Change Plan"),
        ("draft", QUESTIONS[:1], "Answer them or generate a revised Change Plan"),
        ("needs_clarification", [], "Generate a revised Change Plan that addresses the requested changes"),
    ],
)
async def test_an_unresolved_plan_is_not_approved_and_nothing_is_written(db, status, questions, remedy):
    actor = await _admin(db)
    item = await _item(db)
    plan = await _plan(db, item, actor, version=1, status=status, questions=questions)
    before = await _rows(db, item)

    with pytest.raises(HTTPException) as refused:
        # No payload field takes the open questions over.
        await _approve(db, plan.id, actor, reason="Approve anyway.", human_verified_criteria=["AC1"],
                       open_questions=[], evidence={"open_questions": []})

    assert refused.value.status_code == 409
    detail = refused.value.detail
    assert detail["error"] == "clarification_unresolved"
    assert "version 1" in detail["message"] and remedy in detail["message"]
    assert (detail["plan_status"], detail["open_questions"]) == (status, list(questions))
    assert await _rows(db, item) == before
    assert await _decision_count(db, plan) == 0


async def test_the_gate_reads_the_stored_questions_not_a_stale_session_copy(db):
    actor = await _admin(db)
    item = await _item(db)
    plan = await _plan(db, item, actor, version=1, status="ready_for_review", questions=[])
    await db.execute(text("UPDATE work_change_plans SET open_questions_json=:q WHERE id=:id"),
                     {"q": json.dumps(QUESTIONS[:1]), "id": plan.id})
    assert plan.open_questions_json == [], "the session copy is stale"

    with pytest.raises(HTTPException) as refused:
        await _approve(db, plan.id, actor)
    assert refused.value.detail["open_questions"] == QUESTIONS[:1]


@pytest.mark.parametrize(("action", "status"), [("reject", "rejected"), ("request_clarification", "needs_clarification")])
async def test_an_unresolved_plan_can_still_be_rejected_or_sent_back(db, action, status):
    actor = await _admin(db)
    plan = await _plan(db, await _item(db), actor, version=1)
    decided = await decide_change_plan(db, change_plan_id=plan.id, current_user=actor,
                                       payload={"action": action, "reason": "Not clear yet."})
    assert decided["plan"]["status"] == status


async def test_the_resolved_successor_is_approved_and_its_source_is_not(db):
    actor = await _admin(db)
    item = await _item(db)
    source = await _plan(db, item, actor, version=1)
    analysis = json.dumps({"title": "Revised plan", "plan_type": "analysis", "open_questions": []})
    successor = await _answer(db, source, actor, [], answers=ALL_ANSWERED, content=analysis)
    assert (successor["status"], successor["open_questions"]) == ("ready_for_review", [])

    approved = await _approve(db, successor["id"], actor)

    assert approved["plan"]["status"] == "approved" and approved["plan"]["approved_by"] == actor.id
    with pytest.raises(HTTPException) as refused:
        await _approve(db, source.id, actor)
    assert refused.value.status_code == 409 and "superseded" in refused.value.detail


async def test_a_resolved_successor_still_passes_the_coverage_gate(db):
    actor = await _admin(db)
    source = await _plan(db, await _item(db), actor, version=1)
    # The default model answer is a configuration change without acceptance criteria.
    successor = await _answer(db, source, actor, [], answers=ALL_ANSWERED, open_questions=[])
    assert successor["status"] == "ready_for_review"

    with pytest.raises(HTTPException) as refused:
        await _approve(db, successor["id"], actor)
    assert refused.value.status_code == 409
    assert refused.value.detail["error"] == "acceptance_coverage_incomplete"


async def test_the_decision_route_refuses_an_unresolved_plan(client, auth_headers, db):
    plan = await _plan(db, await _item(db), await _admin(db), version=1)
    await db.commit()

    refused = await client.post(f"/api/v1/secure-work/change-plans/{plan.id}/decision", headers=auth_headers,
                                json={"action": "approve", "reason": "Approve anyway."})

    assert refused.status_code == 409, refused.text
    detail = refused.json()["detail"]
    assert (detail["error"], detail["open_questions"]) == ("clarification_unresolved", QUESTIONS)
    await db.refresh(plan)
    assert plan.status == "needs_clarification" and await _decision_count(db, plan) == 0


async def test_the_agent_tool_refuses_an_unresolved_plan(db):
    actor = await _admin(db)
    plan = await _plan(db, await _item(db), actor, version=1)
    scope = await build_work_grant_scope(db, user=actor, grant_id=None, binding=None)

    with pytest.raises(HTTPException) as refused:
        await change_plan_decide(db, user=actor, scope=scope,
                                 arguments={"change_plan_id": plan.id, "action": "approve"})

    assert refused.value.status_code == 409 and refused.value.detail["error"] == "clarification_unresolved"
    assert plan.status == "needs_clarification" and await _decision_count(db, plan) == 0


@pytest.mark.usefixtures("scripted_pool")
async def test_a_workflow_confirmation_refuses_a_contract_with_open_questions(db):
    item = await _item(db)
    admin, run, session = await _start(db, contract_definition(), work_item_id=item.id)
    submitted = await submit_output(db, run, "submit_test_contract",
                                    {"criteria": CRITERIA, "open_questions": QUESTIONS[:1]})
    assert submitted["state"] == "recorded", submitted
    resolution = await run_turn_resolution(db, session, user_message="Clarify.")
    await phase_turn(db, session.id, resolution, ["knowledge_search", "submit_test_contract"])
    waiting = run.node_state["waiting"]
    assert run.current_node_id == "contract" and waiting["payload"]["open_questions"] == QUESTIONS[:1]
    plan: WorkChangePlan = await drafted_plan(db, run)

    with pytest.raises(WorkflowRunError) as refused:
        await perform_action(db, run, user=admin, body={"action": "confirm", "payload_hash": waiting["payload_hash"]})

    assert (refused.value.code, refused.value.status_code) == ("test_contract_refused", 409)
    assert "1 open question(s)" in str(refused.value) and "generate a revised Change Plan" in str(refused.value)
    assert (plan.status, run.current_node_id) == ("needs_clarification", "contract")
    assert await _decision_count(db, plan) == 0
