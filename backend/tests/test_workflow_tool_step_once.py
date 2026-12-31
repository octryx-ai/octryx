"""A configurable tool step that writes is sent at most once; an unproven send pauses the run for a person."""

from __future__ import annotations

import asyncio
import json
import secrets

import pytest
from sqlalchemy import select

from app.models import Approval, WorkflowRunEvent
from app.services.workflow_runs.approvals import decide_pending_approval
from app.services.workflow_runs.engine import published_phased_flow, restart_at, start_phased_run
from app.services.workflow_runs.graph import PhasedNode
from app.services.workflow_runs.pause import continue_run
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.platform.tool_step import tool_step_slot
from app.services.workflow_runs.platform_actions import WAIT, run_platform_action
from app.services.workflow_runs.records import WorkflowRunError, main_session_id
from app.tools import registry
from app.tools.results import annotate_tool_result_payload
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_platform_actions import _item, _run

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
WRITE, READ = "add_jira_comment", "get_jira_ticket"
SECRET = secrets.token_hex(12)
ARGUMENTS = {"ticket_id": "PAY-1", "body": SECRET}
LOST = {"error": "Tool execution failed: ReadTimeout", "tool_execution": {"reason": "tool_exception"}}
REFUSED = {"error": "bad field", "status_code": 400}


def _lost_by(tool, reason, category=None):
    return annotate_tool_result_payload(tool, {"error": "no answer"}, category=category, reason=reason)




def _step(tool=WRITE, *, capability="deliver", arguments=None):
    return {
        "execution_kind": "phased",
        "nodes": [{"id": "start", "type": "start"},
                  {"id": "act", "type": "platform_action", "label": "Send",
                   "config": {"tool": tool, "arguments": ARGUMENTS if arguments is None else arguments,
                              "capability_class": capability}},
                  {"id": "ok", "type": "outcome", "config": {"outcome": "done"}},
                  {"id": "ko", "type": "outcome", "config": {"outcome": "blocked"}}],
        "edges": [{"id": "a", "source_node_id": "start", "target_node_id": "act"},
                  {"id": "b", "source_node_id": "act", "target_node_id": "ok", "when": "succeeded"},
                  {"id": "c", "source_node_id": "act", "target_node_id": "ko", "when": "failed"}],
    }


class Target:
    def __init__(self, monkeypatch):
        self.accepted: list[tuple[str, dict]] = []
        self.answers: list = []
        monkeypatch.setattr(registry, "execute_tool_with_plugins", self.execute)

    async def execute(self, tool, arguments, _context):
        answer = self.answers.pop(0) if self.answers else {"status": "ok"}
        if answer is REFUSED or (isinstance(answer, dict) and answer.get("approval_required")):
            return answer
        self.accepted.append((tool, arguments))
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def target(monkeypatch):
    return Target(monkeypatch)


async def _retry(db, run):
    await continue_run(db, run, user=await admin_user(db), k=1, is_admin=True)


def _slot(run):
    (slot,) = external_writes.writes(run)
    return slot


@pytest.mark.parametrize("answer", [LOST, {"error": "busy", "status_code": 503}, {"error": "withheld"},
                                    {"status": "timeout"}, {"success": False}, RuntimeError("socket closed"),
                                    _lost_by("rest__desk__create", "request_failed"),
                                    _lost_by("mcp__demo__write", "mcp_tool_execution_failed", "provider_failure"),
                                    _lost_by("plugin_write", "plugin_tool_exception", "execution_failed")])
async def test_an_unproven_write_pauses_despite_a_failed_exit_and_is_never_resent(db, target, answer):
    target.answers = [answer]
    run = await _run(db, _step())
    assert (run.status, run.pause_reason, run.outcome) == ("paused", "action_failed", None)
    assert run.node_state["pause"]["action_node_id"] == "act"
    await _retry(db, run)
    assert run.status == "paused" and len(target.accepted) == 1


async def test_a_crash_after_the_send_pauses_the_next_attempt(db, target):
    run = await _run(db, _step(READ))
    target.accepted.clear()
    target.answers = [asyncio.CancelledError()]
    node = PhasedNode("act", "platform_action", "Send", _step()["nodes"][1]["config"])
    run.status, run.node_state = "running", {"entry": 9}
    await db.commit()
    with pytest.raises(asyncio.CancelledError):
        await run_platform_action(db, run, node)
    await db.rollback()
    await db.refresh(run)
    assert [intent["state"] for intent in external_writes.writes(run).values()] == ["dispatching"]
    assert await run_platform_action(db, run, node) == WAIT
    assert run.status == "paused" and len(target.accepted) == 1


async def test_a_receipt_survives_the_rollback_of_the_step(db, target):
    run = await _run(db, _step(READ))
    target.accepted.clear()
    node = PhasedNode("act", "platform_action", "Send", _step()["nodes"][1]["config"])
    run.status, run.node_state = "running", {"entry": 9}
    await db.commit()
    for _ in range(2):
        assert await run_platform_action(db, run, node) == "succeeded"
        await db.rollback()
        await db.refresh(run)
    assert len(target.accepted) == 1


@pytest.mark.parametrize(("applied", "sends"), [(True, 1), (False, 2)])
async def test_a_persons_answer_decides_whether_it_is_sent_again(db, target, applied, sends):
    target.answers = [LOST]
    run = await _run(db, _step())
    external_writes.confirm(run, _slot(run), receipt={"status": "confirmed"} if applied else None)
    await _retry(db, run)
    assert (run.status, run.outcome, len(target.accepted)) == ("completed", "done", sends)


async def test_a_proven_refusal_still_takes_the_failed_exit(db, target):
    target.answers = [REFUSED]
    run = await _run(db, _step())
    assert (run.outcome, external_writes.writes(run), target.accepted) == ("blocked", {}, [])


async def test_a_refusal_before_the_dispatch_is_not_uncertain(db, target):
    run = await _run(db, _step("write_workspace_file", capability="change", arguments={"local_path": "/elsewhere"}))
    assert (run.outcome, external_writes.writes(run), target.accepted) == ("blocked", {}, [])


async def test_a_read_and_a_checkout_follow_the_failed_exit_and_leave_no_intent(db, target):
    for tool, capability in ((READ, "read_only"), ("prepare_github_repository", "change")):
        target.answers = [LOST]
        run = await _run(db, _step(tool, capability=capability))
        assert (run.outcome, external_writes.writes(run)) == ("blocked", {})


@pytest.mark.parametrize("tool", ["run_cli_command", "bash"])
async def test_a_command_is_sent_once_unless_its_step_is_read_only(db, target, tool):
    command = {"command": "deploy"}
    target.answers = [LOST]
    run = await _run(db, _step(tool, arguments=command, capability="change"))
    assert run.status == "paused" and _slot(run).startswith("tool_step:act:")
    target.answers = [LOST]
    assert (await _run(db, _step(tool, arguments=command, capability="read_only"))).outcome == "blocked"


@pytest.mark.parametrize("tool", ["a_tool_nobody_classified", "batch", "start_workflow", "mcp__demo__anything"])
async def test_a_tool_of_unknown_effect_fails_closed(db, target, tool):
    target.answers = [LOST]
    run = await _run(db, _step(tool, arguments={}))
    assert run.status == "paused" and len(target.accepted) == 1


async def test_the_slot_names_the_step_and_its_scope(db, target):
    run = await _run(db, _step(READ))
    node, other = (PhasedNode(name, "platform_action", "Send", {}) for name in ("act", "again"))
    slot = tool_step_slot(run, node, WRITE, ARGUMENTS)
    assert slot == tool_step_slot(run, node, WRITE, dict(reversed(ARGUMENTS.items())))
    different = {tool_step_slot(run, other, WRITE, ARGUMENTS), tool_step_slot(run, node, "http_request", ARGUMENTS),
                 tool_step_slot(run, node, WRITE, {**ARGUMENTS, "body": "other"})}
    run.project_id = "another-workspace"
    different.add(tool_step_slot(run, node, WRITE, ARGUMENTS))
    assert len(different) == 4 and slot not in different


async def test_no_argument_or_credential_reaches_the_stored_run(db, target):
    credential = secrets.token_hex(16)
    target.answers = [RuntimeError(f"rejected token={credential}")]
    run = await _run(db, _step())
    events = (await db.execute(select(WorkflowRunEvent).where(WorkflowRunEvent.run_id == run.id))).scalars()
    stored = json.dumps([run.context, run.node_state, *(event.detail for event in events)], default=str)
    assert "RuntimeError" in stored and SECRET not in stored and credential not in stored


async def test_an_approved_write_is_sent_once_with_the_approved_arguments(db, target):
    admin = await admin_user(db)
    approval = Approval(requested_by=admin.id, action="Approve tool execution", status="pending")
    db.add(approval)
    await db.flush()
    target.answers = [{"approval_required": True, "approval_id": approval.id, "approval_status": "pending"}, LOST]
    run = await _run(db, _step())
    assert (run.status, run.waiting_kind, target.accepted) == ("waiting", "awaiting_tool_approval", [])
    approval.session_id = await main_session_id(db, run)
    await decide_pending_approval(db, approval_id=approval.id, resolved_by=admin.id, status="approved")
    assert (run.status, target.accepted) == ("paused", [(WRITE, ARGUMENTS)])


async def test_a_stale_worker_sends_nothing(db, target, monkeypatch):
    run = await _run(db, _step(READ))
    target.accepted.clear()

    async def lost_claim(_db, _run):
        return False

    monkeypatch.setattr(external_writes, "reclaim_run", lost_claim)
    node = PhasedNode("act", "platform_action", "Send", _step()["nodes"][1]["config"])
    run.node_state = {"entry": 9}
    with pytest.raises(WorkflowRunError, match="changed while"):
        await run_platform_action(db, run, node)
    assert target.accepted == []


async def test_a_new_run_of_the_same_work_item_waits_for_the_unproven_write(db, target):
    item = await _item(db)
    target.answers = [LOST]
    first = await _run(db, _step(), work_item_id=item.id)
    flow, version = await published_phased_flow(db, first.workflow_key, first.project_id)
    second = await start_phased_run(db, user=await admin_user(db), flow=flow, version=version,
                                    project_id=first.project_id, item=item, repository=None, branch=None, session=None)
    assert (first.status, second.status, len(target.accepted)) == ("paused", "paused", 1)


async def test_a_later_pass_may_send_the_same_arguments_again(db, target):
    run = await _run(db, _step())
    await restart_at(db, run, "act", actor_id=None)
    assert len(target.accepted) == 2 and external_writes.writes(run) == {}
