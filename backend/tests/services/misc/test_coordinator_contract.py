import uuid

import pytest
from sqlalchemy import select

from app.models import Project, Session
from app.services.coordinator_contract import load_coordinator_state_contract
from app.services.session_contracts.child_limits import (
    CHILD_TASK_KEY,
    ORIGIN_CHILD,
    STATE_FAILED,
    STATE_FINISHED,
    STATE_QUEUED,
    STATE_RUNNING,
)


def _child(root: Session, state: str, index: int) -> Session:
    return Session(id=str(uuid.uuid4()), user_id=root.user_id, project_id=root.project_id, status="active",
                   origin=ORIGIN_CHILD, parent_session_id=root.id, sub_agent_depth=1,
                   metadata_={CHILD_TASK_KEY: {"title": f"Task {index}", "prompt": "p", "state": state,
                                               "index": index}})


async def _root_with(db, user, *states: str) -> tuple[Session, list[Session]]:
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    root = Session(id=str(uuid.uuid4()), user_id=user.id, project_id=project.id, status="active",
                   metadata_={"title": "Coordinator Root"})
    children = [_child(root, state, index) for index, state in enumerate(states)]
    db.add_all([root, *children])
    await db.commit()
    return root, children


@pytest.mark.asyncio
async def test_finished_children_roll_up_with_their_failures(db, auth_user):
    root, children = await _root_with(db, auth_user, STATE_FINISHED, STATE_FAILED)

    payload = await load_coordinator_state_contract(db, session_id=root.id)

    assert payload.coordinator_mode == "child_sessions"
    assert payload.aggregate_status == "completed_with_failures"
    assert sorted(payload.child_session_ids) == sorted(child.id for child in children)
    assert payload.progress_counts["completed_children"] == 1 and payload.progress_counts["failed_children"] == 1
    assert payload.synthesis_ready is True and payload.can_stop is False


@pytest.mark.asyncio
async def test_running_and_queued_children_are_in_progress(db, auth_user):
    root, _children = await _root_with(db, auth_user, STATE_RUNNING, STATE_QUEUED, STATE_FINISHED)

    payload = await load_coordinator_state_contract(db, session_id=root.id)

    assert payload.aggregate_status == "children_in_progress"
    assert (payload.progress_counts["running_children"], payload.progress_counts["queued_children"]) == (1, 1)
    assert payload.progress_ratio == pytest.approx(1 / 3)
    assert payload.synthesis_ready is False and payload.can_stop is True


@pytest.mark.asyncio
@pytest.mark.parametrize(("metadata", "mode"), [({}, "direct"), ({"workflow_id": "wf-1"}, "deterministic_workflow")])
async def test_a_root_without_children_reports_its_own_run(db, auth_user, metadata, mode):
    root, _children = await _root_with(db, auth_user)
    root.metadata_ = {**root.metadata_, **metadata}
    root.status = "running"
    await db.commit()

    payload = await load_coordinator_state_contract(db, session_id=root.id)

    assert (payload.coordinator_mode, payload.aggregate_status) == (mode, "in_progress")
    assert payload.child_session_ids == [] and payload.can_stop is True
