"""A run acts as its requester only while that identity still has access: on resume and before each tool call."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete, event, select, update

from app.models import Approval, Project, User, UserProject, UserRole, WorkflowRun
from app.models.integration.webhook import Webhook
from app.models.runtime.secure_work import WorkItem
from app.services.pr_review_bot.bot_user import ensure_review_bot_user
from app.services.webhook_service_user import ensure_webhook_service_user
from app.services.workflow_runs import approvals, hitl_decisions
from app.services.workflow_runs.approvals import decide_pending_approval
from app.services.workflow_runs.pause import continue_run
from app.services.workflow_runs.platform.dispatch import CLASS_PERMISSION, dispatch_as, dispatch_tool
from app.services.workflow_runs.records import main_session_id, new_chat_session, start_run
from app.services.workspace_integrations.principal import create_principal
from app.tools import registry
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.phased_workflow_fixtures import admin_user, publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_platform_actions import _definition

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
REVOKED = "requester_access_revoked"


@pytest.fixture
def tool(monkeypatch):
    calls, answers = [], []

    async def execute(name, _arguments, context):
        calls.append((name, context.user_id))
        return answers.pop(0) if answers else {"status": "created"}

    monkeypatch.setattr(registry, "execute_tool_with_plugins", execute)
    execute.calls, execute.answers = calls, answers
    return execute


async def _deactivate(db, user_id, _workspace):
    # Behind the session's back: the loaded user still says active.
    await db.execute(update(User).where(User.id == user_id).values(is_active=False)
                     .execution_options(synchronize_session=False))


async def _remove_member(db, user_id, workspace):
    await db.execute(delete(UserProject).where(UserProject.user_id == user_id, UserProject.project_id == workspace))


async def _close_workspace(db, _user_id, workspace):
    await db.execute(update(Project).where(Project.id == workspace).values(is_active=False)
                     .execution_options(synchronize_session=False))


REVOCATIONS = [_deactivate, _remove_member, _close_workspace]


async def _waiting(db, tool):
    workspace = await seed_workspace(db)
    requester = await db.get(User, await seed_member(db, workspace_id=workspace, role="member"))
    approval = Approval(requested_by=requester.id, action="Approve tool execution for add_jira_comment",
                        status="pending")
    key = f"PAY-{uuid.uuid4().hex[:4].upper()}"
    item = WorkItem(source_type="jira", source_instance="test", source_key=key, source_project_key="PAY",
                    title="Totals round down", project_id=workspace, work_state="development")
    db.add_all([approval, item])
    await db.flush()
    tool.answers.append({"approval_required": True, "approval_id": approval.id, "approval_status": "pending"})
    run = await start_run(
        db, user=requester, workflow_key=await publish_phased(db, _definition("jira.comment",
                                                                             {"text_from": "work_item"})),
        project_id=workspace, work_item_id=item.id, session=await new_chat_session(db, requester, workspace))
    assert (run.status, run.waiting_kind) == ("waiting", "awaiting_tool_approval")
    approval.session_id = await main_session_id(db, run)
    await db.flush()
    return run, approval, requester, workspace


async def _bare_run(db, user_id, workspace, status="running"):
    run = WorkflowRun(project_id=workspace, workflow_kind="phased", workflow_key="test", requested_by=user_id,
                      status=status, current_node_id="act", node_state={"entry": 1}, context={})
    db.add(run)
    await db.flush()
    return run


async def _comment(db, run):
    return await dispatch_tool(db, run, "add_jira_comment", {"ticket_id": "PAY-1"}, capability_class="deliver")


@pytest.mark.parametrize("revoke", REVOCATIONS)
@pytest.mark.parametrize("status", ["approved", "rejected"])
async def test_a_decision_after_revocation_pauses_the_run_without_the_tool(db, tool, revoke, status):
    run, approval, requester, workspace = await _waiting(db, tool)
    await revoke(db, requester.id, workspace)
    await decide_pending_approval(db, approval_id=approval.id, resolved_by=(await admin_user(db)).id, status=status)
    assert approval.status == status
    assert (run.status, run.pause_reason) == ("paused", "needs_configuration")
    assert run.node_state["pause"]["code"] == REVOKED and len(tool.calls) == 1


async def test_restored_access_lets_the_paused_step_run_once(db, tool):
    run, approval, requester, workspace = await _waiting(db, tool)
    await _remove_member(db, requester.id, workspace)
    admin = await admin_user(db)
    await decide_pending_approval(db, approval_id=approval.id, resolved_by=admin.id, status="approved")
    await continue_run(db, run, user=admin, k=1, is_admin=True)  # still revoked: the dispatch itself holds it
    assert (run.status, run.node_state["pause"]["code"], len(tool.calls)) == ("paused", REVOKED, 1)
    db.add(UserProject(user_id=requester.id, project_id=workspace, role="member"))
    await db.flush()
    await continue_run(db, run, user=admin, k=1, is_admin=True)
    assert (run.status, run.outcome) == ("completed", "done")
    assert tool.calls == [("add_jira_comment", requester.id)] * 2


async def test_a_run_approval_after_revocation_records_no_decision(db, monkeypatch):
    workspace = await seed_workspace(db)
    requester = await seed_member(db, workspace_id=workspace, role="member")
    run = await _bare_run(db, requester, workspace, status="waiting")
    approval = Approval(requested_by=requester, action="workflow_run.approval", status="approved",
                        approved_by=(await admin_user(db)).id)
    db.add(approval)
    await db.flush()
    run.waiting_kind = "awaiting_approval"
    run.node_state = {"entry": 1, "waiting": {"kind": "awaiting_approval", "approval_id": approval.id}}
    await db.flush()
    await _deactivate(db, requester, workspace)

    def never(*_args, **_kwargs):
        raise AssertionError("a decision was recorded")

    monkeypatch.setattr(hitl_decisions, "record_decision", never)
    await approvals.on_approval_decided(db, approval)
    assert (run.status, run.node_state["pause"]["code"]) == ("paused", REVOKED)


@pytest.mark.parametrize("revoke", REVOCATIONS)
async def test_dispatch_checks_the_requester_before_the_tool(db, tool, revoke):
    workspace = await seed_workspace(db)
    requester = await seed_member(db, workspace_id=workspace, role="member")
    run = await _bare_run(db, requester, workspace)
    assert (await _comment(db, run)).ok
    await revoke(db, requester, workspace)
    refused = await _comment(db, run)
    assert (refused.ok, refused.failure_class, refused.result["code"]) == (False, CLASS_PERMISSION, REVOKED)
    assert run.status == "paused" and tool.calls == [("add_jira_comment", requester)]
    read = await dispatch_as(db, user_id=requester, project_id=workspace, tool="get_jira_ticket", arguments={},
                             capability_class="read_only")
    assert read.result["code"] == REVOKED and len(tool.calls) == 1


async def test_a_refused_call_never_reopens_a_finished_run(db, tool):
    workspace = await seed_workspace(db)
    requester = await seed_member(db, workspace_id=workspace, role="member")
    run = await _bare_run(db, requester, workspace, status="completed")
    await _deactivate(db, requester, workspace)
    assert not (await _comment(db, run)).ok
    assert run.status == "completed" and tool.calls == []


async def _webhook(db, workspace):
    from app.models import Task

    owner = await seed_member(db, workspace_id=workspace)
    task = Task(name="alert", owner_id=owner, project_id=workspace, task_type="agent",
                dispatch_binding="task_definition")
    db.add(task)
    await db.flush()
    hook = Webhook(name="alerts", task_id=task.id, project_id=workspace, owner_id=owner)
    db.add(hook)
    await db.flush()
    return await ensure_webhook_service_user(db, hook)


async def _review_bot(db, workspace):
    return await ensure_review_bot_user(db, workspace)


async def _integration(db, workspace):
    return await create_principal(db, integration_id=uuid.uuid4().hex, workspace_id=workspace, name="CI")


@pytest.mark.parametrize("provision", [_webhook, _review_bot, _integration])
async def test_a_service_identity_keeps_acting_as_itself_until_it_is_revoked(db, tool, provision):
    workspace = await seed_workspace(db)
    service = await provision(db, workspace)
    run = await _bare_run(db, service.id, workspace)
    assert (await _comment(db, run)).ok and tool.calls == [("add_jira_comment", service.id)]
    await _remove_member(db, service.id, workspace)
    assert not (await _comment(db, run)).ok and len(tool.calls) == 1


async def test_a_webhook_account_without_its_exact_viewer_binding_is_refused(db, tool):
    workspace = await seed_workspace(db)
    service = await _webhook(db, workspace)
    await db.execute(delete(UserRole).where(UserRole.user_id == service.id))
    assert not (await _comment(db, await _bare_run(db, service.id, workspace))).ok
    assert tool.calls == []


async def test_a_second_decision_never_runs_the_step_again(db, tool):
    run, approval, _requester, _workspace = await _waiting(db, tool)
    admin = await admin_user(db)
    assert await decide_pending_approval(db, approval_id=approval.id, resolved_by=admin.id, status="approved")
    assert await decide_pending_approval(db, approval_id=approval.id, resolved_by=admin.id, status="rejected") is None
    assert (run.status, approval.status, len(tool.calls)) == ("completed", "approved", 2)


@pytest.mark.parametrize("entrance", ["card", "approvals"])
async def test_both_entrances_claim_the_run_before_the_approval(db, tool, entrance):
    from app.services.workflow_runs.access import require_run_action

    run, approval, requester, _workspace = await _waiting(db, tool)
    await db.commit()
    statements = []

    def record(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(" ".join(statement.split()))

    engine = (await db.connection()).sync_connection.engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        if entrance == "card":
            claimed = await require_run_action(db, run.id, requester, "approve_tool")
            await hitl_decisions.decide(db, claimed, user=requester, action="approve_tool", body={})
        else:
            await decide_pending_approval(db, approval_id=approval.id, resolved_by=requester.id, status="approved")
    finally:
        event.remove(engine, "before_cursor_execute", record)
    claim = next(i for i, sql in enumerate(statements) if sql.startswith("UPDATE workflow_runs SET state_version"))
    decided = next(i for i, sql in enumerate(statements) if sql.startswith("UPDATE approvals"))
    locked = max(i for i, sql in enumerate(statements[:decided]) if "FROM approvals WHERE approvals.id" in sql)
    assert claim < locked < decided
    assert (await db.scalar(select(WorkflowRun.status).where(WorkflowRun.id == run.id))) == "completed"
