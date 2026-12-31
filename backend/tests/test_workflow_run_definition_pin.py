"""A run follows the exact definition it started from, across publishes, legacy runs and an altered or lost version."""

from __future__ import annotations

import copy

import pytest
from sqlalchemy import select, update

from app.models import Approval, FlowDefinition, FlowDefinitionVersion, WorkflowRun, WorkflowRunDecision
from app.services.flow_definitions import publish_flow_definition_version
from app.services.flow_draft_service import save_flow_draft
from app.services.workflow_runs.actions import perform_action
from app.services.workflow_runs.approvals import decide_pending_approval
from app.services.workflow_runs.engine import resolve_current_node, restart_at
from app.services.workflow_runs.graph import graph_for_run
from app.services.workflow_runs.pause import continue_run
from app.services.workflow_runs.records import WorkflowRunError, new_chat_session, start_run
from tests.phased_workflow_fixtures import admin_user, publish_phased, reviewer_user, run_workspace
from tests.prompt_catalog_publish_support import second_admin
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

pytestmark = [pytest.mark.usefixtures("scripted_pool"), pytest.mark.asyncio]

PIN = "definition_pin"
CONFIRM = {"id": "ask", "type": "user_confirmation", "label": "Go on?", "config": {"subject": "advance"}}
APPROVE = {"id": "ask", "type": "approval", "label": "Deploy", "config": {"unlocks": "The deploy job."}}


def _definition(node: dict, yes: str, no: str) -> dict:
    return {
        "execution_kind": "phased",
        "nodes": [
            {"id": "start", "type": "start"}, copy.deepcopy(node),
            {"id": "done", "type": "outcome", "config": {"outcome": "done"}},
            {"id": "blocked", "type": "outcome", "config": {"outcome": "blocked"}},
        ],
        "edges": [
            {"id": "first", "source_node_id": "start", "target_node_id": "ask"},
            {"id": "yes", "source_node_id": "ask", "target_node_id": "done", "when": yes},
            {"id": "no", "source_node_id": "ask", "target_node_id": "blocked", "when": no},
        ],
    }


def _swapped(definition: dict) -> dict:
    changed = copy.deepcopy(definition)
    for edge in changed["edges"][1:]:
        edge["target_node_id"] = "blocked" if edge["target_node_id"] == "done" else "done"
    return changed


async def _start(db, node: dict, yes: str, no: str):
    admin = await admin_user(db)
    definition = _definition(node, yes, no)
    key = await publish_phased(db, definition)
    workspace_id = await run_workspace(db, admin)
    run = await start_run(db, user=admin, workflow_key=key, project_id=workspace_id,
                          session=await new_chat_session(db, admin, workspace_id))
    assert (run.status, run.current_node_id) == ("waiting", "ask")
    return admin, run


async def _confirmation(db):
    return await _start(db, CONFIRM, "confirmed", "changed")


async def _approval(db):
    return await _start(db, APPROVE, "approved", "rejected")


async def _stored(db, run) -> dict:
    return copy.deepcopy((await db.execute(select(FlowDefinitionVersion.definition_json).where(
        FlowDefinitionVersion.id == run.flow_definition_version_id))).scalar_one())


async def _store(db, run, definition: dict) -> None:
    await db.execute(update(FlowDefinitionVersion).where(FlowDefinitionVersion.id == run.flow_definition_version_id)
                     .values(definition_json=definition))
    await db.flush()


async def _publish_next(db, run, definition: dict) -> str:
    flow = (await db.execute(select(FlowDefinition).where(FlowDefinition.key == run.workflow_key))).scalar_one()
    saved = await save_flow_draft(db, flow_id=flow.id, current_user=await admin_user(db), payload={
        "expected_latest_version_id": flow.current_version_id, "definition": definition, "name": flow.name})
    draft = max(saved["versions"], key=lambda item: item["version"])
    await publish_flow_definition_version(db, version_id=draft["id"], current_user=await reviewer_user(db))
    return draft["id"]


async def _decisions(db, run) -> list[WorkflowRunDecision]:
    return list((await db.scalars(select(WorkflowRunDecision).where(WorkflowRunDecision.run_id == run.id))).all())


def _confirm(run) -> dict:
    return {"action": "confirm", "payload_hash": run.node_state["waiting"]["payload_hash"]}


def _unpin(run) -> None:
    run.context = {key: value for key, value in run.context.items() if key != PIN}


@pytest.mark.parametrize("legacy", [False, True])
async def test_a_publish_moves_new_runs_only(db, legacy):
    admin, run = await _confirmation(db)
    pinned = run.flow_definition_version_id
    if legacy:
        _unpin(run)
    new_version = await _publish_next(db, run, _swapped(await _stored(db, run)))
    newer = await start_run(db, user=admin, workflow_key=run.workflow_key, project_id=run.project_id,
                            session=await new_chat_session(db, admin, run.project_id))
    assert (run.flow_definition_version_id, newer.flow_definition_version_id) == (pinned, new_version)
    await perform_action(db, run, user=admin, body=_confirm(run))
    await perform_action(db, newer, user=admin, body=_confirm(newer))
    assert (run.outcome, newer.outcome) == ("done", "blocked")


async def test_a_run_records_the_digest_of_its_definition_over_any_supplied_one(db):
    admin, run = await _confirmation(db)
    other = await start_run(db, user=admin, workflow_key=run.workflow_key, project_id=run.project_id,
                            context={PIN: "sha256:forged"})
    assert run.context[PIN].startswith("sha256:")
    assert other.context[PIN] == run.context[PIN]


async def test_a_confirmation_is_refused_on_an_altered_definition_and_works_once_restored(db):
    admin, run = await _confirmation(db)
    original = await _stored(db, run)
    await _store(db, run, _swapped(original))
    with pytest.raises(WorkflowRunError) as refused:
        await perform_action(db, run, user=admin, body=_confirm(run))
    assert (refused.value.code, refused.value.status_code, refused.value.state) == (
        "definition_changed", 409, "needs_configuration")
    assert (run.status, run.current_node_id) == ("waiting", "ask") and not await _decisions(db, run)
    await _store(db, run, original)
    await perform_action(db, run, user=admin, body=_confirm(run))
    assert run.outcome == "done"


async def test_an_approval_never_carries_over_to_an_altered_definition(db):
    admin, run = await _approval(db)
    original, first = await _stored(db, run), run.node_state["waiting"]["approval_id"]
    await _store(db, run, _swapped(original))
    # The generic approval surface, not the run card.
    await decide_pending_approval(db, approval_id=first, resolved_by=(await second_admin(db)).id, status="approved")
    assert (run.status, run.pause_reason, run.current_node_id) == ("paused", "needs_configuration", "ask")
    assert run.node_state["pause"]["code"] == "definition_changed"
    assert not await _decisions(db, run) and "four_eyes" not in run.context

    await continue_run(db, run, user=admin, k=1, is_admin=True)
    assert (run.status, run.pause_reason) == ("paused", "needs_configuration")  # still altered: still held

    await _store(db, run, original)
    await continue_run(db, run, user=admin, k=1, is_admin=True)
    second = run.node_state["waiting"]["approval_id"]
    assert run.waiting_kind == "awaiting_approval" and second != first
    assert (await db.get(Approval, second)).status == "pending"


async def test_an_approval_stays_bound_to_the_pinned_version_across_a_publish(db):
    _admin, run = await _approval(db)
    approval_id = run.node_state["waiting"]["approval_id"]
    await _publish_next(db, run, _swapped(await _stored(db, run)))
    await perform_action(db, run, user=await second_admin(db), body={"action": "approve"})
    assert run.outcome == "done"
    assert [item.payload["approval_id"] for item in await _decisions(db, run)] == [approval_id]


async def test_a_missing_definition_holds_the_run_instead_of_failing_it(db):
    admin, run = await _confirmation(db)
    await db.flush()
    await db.execute(update(WorkflowRun).where(WorkflowRun.id == run.id).values(flow_definition_version_id=None))
    await db.refresh(run)
    with pytest.raises(WorkflowRunError) as refused:
        await perform_action(db, run, user=admin, body=_confirm(run))
    assert (refused.value.code, refused.value.state) == ("definition_missing", "needs_configuration")
    await resolve_current_node(db, run, value="confirmed", actor_id=admin.id)
    assert (run.status, run.pause_reason, run.completed_at) == ("paused", "needs_configuration", None)
    assert run.node_state["pause"]["code"] == "definition_missing"


async def test_every_engine_entry_holds_an_altered_definition(db):
    admin, run = await _confirmation(db)
    await _store(db, run, _swapped(await _stored(db, run)))
    await restart_at(db, run, node_id="done", actor_id=admin.id)
    assert (run.status, run.current_node_id) == ("paused", "ask")
    assert run.node_state["pause"]["resume"] == {"kind": "restart", "node_id": "done"}


async def test_a_run_from_before_the_digest_keeps_its_version_and_goes_on(db):
    admin, run = await _confirmation(db)
    _unpin(run)
    await perform_action(db, run, user=admin, body=_confirm(run))
    assert run.outcome == "done" and PIN not in run.context


async def test_moving_a_box_on_the_canvas_is_no_change_of_the_definition(db):
    admin, run = await _confirmation(db)
    await _store(db, run, {**await _stored(db, run), "layout": {"nodes": {"ask": {"x": 4.0, "y": 2.0}}}})
    await perform_action(db, run, user=admin, body=_confirm(run))
    assert run.outcome == "done"
    assert set((await graph_for_run(db, run)).nodes) == {"start", "ask", "done", "blocked"}
