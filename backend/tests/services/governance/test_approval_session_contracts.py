"""Approvals reach chat sessions through the session contracts only, with the same rights and run states."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models import Approval, Session, SessionCollaborator, User
from app.models.project.task import Task, TaskRun
from app.services.approval.access import require_approval_visible, require_sessionless_approval_access
from app.services.approval.request_service import ensure_approval_request
from app.services.session.run_state import set_session_run_state
from app.services.session_contracts.run_pause import record_run_not_running
from app.services.session_contracts.run_state import (
    RUN_STATUS_AWAITING_APPROVAL,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_FAILED,
    RUN_STATUS_IN_PROGRESS,
    RUN_STATUS_STOPPED,
    get_session_run_completion_reason,
    get_session_run_status,
)
from app.services.workflow_runs.approvals import decide_pending_approval
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges


async def _user(db, label: str) -> User:
    name = f"{label}-{uuid.uuid4().hex[:8]}"
    user = User(id=str(uuid.uuid4()), username=name, email=f"{name}@example.com", password_hash="x", is_active=True)
    db.add(user)
    await db.flush()
    return user


async def _session(db, owner: User) -> Session:
    session = Session(id=str(uuid.uuid4()), user_id=owner.id, metadata_={})
    db.add(session)
    await db.flush()
    return session


def test_approval_has_no_edge_to_the_session_engine():
    sources = {path: text for path, text in app_sources().items()
               if package_of(path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")) in {
                   "app.services.approval", "app.services.session", "app.services.session_contracts"}}
    graph, _private = python_edges(index_sources(sources))
    assert graph["app.services.approval"] == {"app.services.session_contracts"}


@pytest.mark.parametrize("status", [RUN_STATUS_AWAITING_APPROVAL, RUN_STATUS_COMPLETED, RUN_STATUS_STOPPED])
def test_a_paused_run_is_recorded_exactly_as_the_session_engine_records_it(status):
    before = {"keep": 1, "run_status": RUN_STATUS_IN_PROGRESS, "run_completion_reason": "old"}
    contract, engine = SimpleNamespace(metadata_=dict(before)), SimpleNamespace(metadata_=dict(before))
    record_run_not_running(contract, status, "approval_required")
    set_session_run_state(engine, status, "approval_required")
    assert contract.metadata_ == engine.metadata_


@pytest.mark.parametrize("status", [RUN_STATUS_IN_PROGRESS, RUN_STATUS_FAILED, "", "unknown"])
def test_the_contract_never_starts_or_fails_a_run(status):
    session = SimpleNamespace(metadata_={"keep": 1})
    with pytest.raises(ValueError, match="session engine"):
        record_run_not_running(session, status, "x")
    assert session.metadata_ == {"keep": 1}


@pytest.mark.asyncio
@pytest.mark.parametrize(("decision", "status", "reason"), [
    ("approved", RUN_STATUS_COMPLETED, "approval_approved"),
    ("rejected", RUN_STATUS_STOPPED, "approval_rejected"),
    ("expired", RUN_STATUS_STOPPED, "approval_timed_out"),
])
async def test_requesting_and_deciding_move_the_session_run_state(db, decision, status, reason):
    owner = await _user(db, "owner")
    session = await _session(db, owner)
    approval = await ensure_approval_request(db, requested_by=owner.id, action="Do it", session_id=session.id)
    assert (session.status, get_session_run_status(session), get_session_run_completion_reason(session)) == (
        "pending_approval", RUN_STATUS_AWAITING_APPROVAL, "approval_required")

    await decide_pending_approval(db, approval_id=approval.id, resolved_by=owner.id, status=decision)
    assert (session.status, get_session_run_status(session), get_session_run_completion_reason(session)) == (
        "active", status, reason)


@pytest.mark.asyncio
async def test_a_session_approval_is_visible_by_the_session_rule(db, auth_user):
    owner, observer, stranger = await _user(db, "owner"), await _user(db, "observer"), await _user(db, "stranger")
    session = await _session(db, owner)
    db.add(SessionCollaborator(session_id=session.id, user_id=observer.id, role="observer", invited_by=owner.id))
    approval = Approval(id=str(uuid.uuid4()), requested_by=owner.id, action="Do it", session_id=session.id)
    db.add(approval)
    await db.flush()

    for reader in (owner, observer, auth_user):
        assert await require_approval_visible(db, approval=approval, user_id=reader.id) is approval
    with pytest.raises(HTTPException) as unseen:
        await require_approval_visible(db, approval=approval, user_id=stranger.id)
    assert (unseen.value.status_code, unseen.value.detail) == (404, "Approval not found")


@pytest.mark.asyncio
async def test_deciding_a_task_run_approval_needs_write_access_to_its_session(db, auth_user):
    owner, observer, stranger = await _user(db, "owner"), await _user(db, "observer"), await _user(db, "stranger")
    session = await _session(db, owner)
    db.add(SessionCollaborator(session_id=session.id, user_id=observer.id, role="observer", invited_by=owner.id))
    task = Task(id=str(uuid.uuid4()), name="task", owner_id=auth_user.id, dispatch_binding="workflow_run")
    db.add(task)
    await db.flush()
    run = TaskRun(id=str(uuid.uuid4()), task_id=task.id, session_id=session.id, started_by=auth_user.id)
    db.add(run)
    await db.flush()
    approval = Approval(id=str(uuid.uuid4()), requested_by=auth_user.id, action="Do it", task_run_id=run.id)
    db.add(approval)
    await db.flush()

    await require_sessionless_approval_access(db, approval=approval, user_id=owner.id)
    assert await require_approval_visible(db, approval=approval, user_id=observer.id) is approval
    for user, code, detail in ((observer, 403, "Contributor access required"), (stranger, 404, "Approval not found")):
        with pytest.raises(HTTPException) as refused:
            await require_sessionless_approval_access(db, approval=approval, user_id=user.id)
        assert (refused.value.status_code, refused.value.detail) == (code, detail)
