"""Access is decided on each use, including after sign-in and while waiting for a run lock."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import update

from app.models import Approval, User, UserProject, WorkflowRun
from app.services.access_control import get_project_role_for_user
from app.services.agent_gateway.identity import authorize_login_workspace
from app.services.knowledge.access.authorization import (
    WorkspaceWriteForbiddenError,
    authorize_tool_workspace,
    authorize_workspace,
)
from app.services.knowledge.ledger.errors import WorkspaceNotAccessibleError
from app.services.mcp_knowledge import mcp_list_projects
from app.services.workflow_runs import access
from app.services.workflow_runs.approvals import decide_pending_approval
from app.services.workflow_runs.attention import inbox_items
from app.services.workflow_runs.records import WorkflowRunError
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

pytestmark = pytest.mark.asyncio


async def _case(db, role="member"):
    workspace = await seed_workspace(db)
    user = await db.get(User, await seed_member(db, workspace_id=workspace, role=role))
    run = WorkflowRun(project_id=workspace, workflow_kind="phased", workflow_key="test", requested_by=user.id,
                      status="paused")
    db.add(run)
    await db.flush()
    return workspace, user, run


@pytest.mark.parametrize("role", ["reader", "author", "reviewer", "admin", "owner"])
async def test_entry_points_require_current_membership_and_preserve_author_rules(db, role):
    workspace, user, run = await _case(db, role)
    context = SimpleNamespace(bound_project_ids=(workspace,))
    assert await authorize_login_workspace(db, user, context, workspace) == (workspace, None)
    assert await get_project_role_for_user(db, user.id, workspace) == role
    assert (await mcp_list_projects(db, user=user, bound_project_ids=[workspace]))["projects"][0]["id"] == workspace
    assert await access.run_access(db, run, user) == "write"
    if role in {"admin", "owner"}:
        assert (await authorize_workspace(db, current_user=user, workspace_id=workspace, require_author=True)).may_author
    else:
        with pytest.raises(WorkspaceWriteForbiddenError):
            await authorize_workspace(db, current_user=user, workspace_id=workspace, require_author=True)

    await db.delete(await db.get(UserProject, (user.id, workspace)))
    await db.flush()
    assert (await authorize_login_workspace(db, user, context, workspace))[1].http_status == 403
    assert await get_project_role_for_user(db, user.id, workspace) is None
    assert not (await mcp_list_projects(db, user=user, bound_project_ids=[workspace]))["projects"]
    with pytest.raises(WorkspaceNotAccessibleError):
        await authorize_tool_workspace(db, user_id=user.id, project_id=workspace, allowed_project_ids=[workspace])
    assert await access.run_access(db, run, user) == "none"
    assert not await inbox_items(db, user.id)
    with pytest.raises(WorkflowRunError, match="does not exist"):
        await access.require_run_action(db, run.id, user, "continue")


async def test_membership_is_rechecked_after_waiting_for_a_run_claim(db, monkeypatch):
    workspace, user, run = await _case(db)

    async def claim(session, row):
        await session.delete(await session.get(UserProject, (user.id, workspace)))
        await session.flush()
        return row

    monkeypatch.setattr(access, "lock_run", claim)
    with pytest.raises(WorkflowRunError, match="does not exist"):
        await access.require_run_action(db, run.id, user, "continue")


async def test_inactive_identity_in_a_warm_session_loses_access(db):
    workspace, user, run = await _case(db)
    await db.execute(update(User).where(User.id == user.id).values(is_active=False)
                     .execution_options(synchronize_session=False))
    assert user.is_active
    assert await get_project_role_for_user(db, user.id, workspace) is None
    assert await access.run_access(db, run, user) == "none"
    assert not (await mcp_list_projects(db, user=user, bound_project_ids=None))["projects"]
    with pytest.raises(WorkspaceNotAccessibleError):
        await authorize_workspace(db, current_user=user, workspace_id=workspace)


@pytest.mark.parametrize("actor", [None, "", "  "])
async def test_no_anonymous_governance_decision(db, actor):
    workspace, user, _ = await _case(db)
    approval = Approval(requested_by=user.id, action="review", workspace_id=workspace, status="pending")
    db.add(approval)
    await db.flush()
    with pytest.raises(HTTPException) as refused:
        await decide_pending_approval(db, approval_id=approval.id, resolved_by=actor, status="approved")
    assert refused.value.status_code == 409
    await db.refresh(approval)
    assert approval.status == "pending"


async def test_cached_requester_cannot_override_four_eyes(db):
    workspace, user, _ = await _case(db)
    other = await seed_member(db, workspace_id=workspace, role="admin")
    approval = Approval(requested_by=user.id, action="review", workspace_id=workspace, status="pending")
    db.add(approval)
    await db.flush()
    await db.execute(update(Approval).where(Approval.id == approval.id).values(requested_by=other)
                     .execution_options(synchronize_session=False))
    with pytest.raises(HTTPException) as refused:
        await decide_pending_approval(db, approval_id=approval.id, resolved_by=other, status="approved")
    assert refused.value.status_code == 409


async def test_empty_grant_is_not_an_unrestricted_membership(db):
    workspace, user, _ = await _case(db)
    assert not (await mcp_list_projects(db, user=user, bound_project_ids=[]))["projects"]
    context = SimpleNamespace(bound_project_ids=())
    assert (await authorize_login_workspace(db, user, context, workspace))[1].http_status == 403


async def test_denial_reports_runtime_mode_without_logging_identifiers(db, caplog):
    from app.services.policy_evaluation.runtime import current_runtime
    from app.services.workspace_access.access_decision import decision

    workspace, user, _ = await _case(db)
    with caplog.at_level("INFO", logger="app.services.project.access_decision"):
        result = decision(user.id, workspace, "knowledge.read", source_id="restricted-reference",
                          allowed=False, refusal="source_unavailable")
    assert not result.allowed and result.policy_mode == current_runtime().mode
    assert result.source_id == "restricted-reference"
    assert f"action=knowledge.read reason=source_unavailable policy_mode={result.policy_mode}" in caplog.text
    for identifier in (user.id, workspace, result.source_id):
        assert identifier not in caplog.text and identifier not in repr(result)


async def test_image_role_maintenance_is_local_and_cannot_grant_normal_access(db):
    from app.services.plugins.image import service_user
    from app.services.project.private_workspace import ensure_private_workspace
    from app.services.work_role_model.image_scope import image_role_update, visible_catalog

    workspace, person, _ = await _case(db)
    other = await seed_workspace(db)
    private = await ensure_private_workspace(db, person)
    service = await service_user(db)
    assert not service.is_active
    assert not await visible_catalog(db, service, workspace)
    with pytest.raises(RuntimeError), image_role_update(db, person, other):
        pytest.fail("Only the image principal may enter maintenance")
    with image_role_update(db, service, workspace):
        assert await visible_catalog(db, service, workspace)
        assert not await visible_catalog(db, service, other)
        assert await get_project_role_for_user(db, service.id, workspace) is None
    with image_role_update(db, service, private.id):
        assert not await visible_catalog(db, service, private.id)
    assert not await visible_catalog(db, service, workspace)
