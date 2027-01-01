"""Coordinator control chooses which supplied stop actions run, and in which order."""

import uuid

import pytest
from fastapi import HTTPException

from app.models import Session
from app.services.coordinator_control import CoordinatorStopActions, apply_coordinator_control
from app.services.session_contracts.child_limits import CHILD_TASK_KEY, ORIGIN_CHILD, STATE_CANCELLED, STATE_RUNNING
from app.services.session_contracts.child_tasks import children_of, set_task


class _RecordedStops:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def stop_turn(self, db, session):
        self.calls.append(("stop_turn", session.id))
        session.status = "active"
        await db.commit()

    async def cancel_children(self, db, *, parent, user_id, session_ids):
        self.calls.append(("cancel_children", parent.id, user_id, session_ids))
        for child in await children_of(db, parent.id):
            set_task(child, state=STATE_CANCELLED)
        await db.commit()
        return {"state": "cancelled"}

    def actions(self) -> CoordinatorStopActions:
        return CoordinatorStopActions(stop_turn=self.stop_turn, cancel_children=self.cancel_children)


async def _root(db, user_id: str, *, status: str, child_state: str | None = None) -> Session:
    root = Session(id=str(uuid.uuid4()), user_id=user_id, status=status, metadata_={})
    db.add(root)
    await db.flush()
    if child_state:
        task = {"title": "Map the API", "prompt": "p", "state": child_state, "index": 0}
        db.add(Session(id=str(uuid.uuid4()), user_id=user_id, status="active", origin=ORIGIN_CHILD,
                       parent_session_id=root.id, sub_agent_depth=1, metadata_={CHILD_TASK_KEY: task}))
    await db.commit()
    return root


async def _stop(db, root: Session, user_id: str, stops: _RecordedStops):
    return await apply_coordinator_control(db, session_id=root.id, user_id=user_id, action="stop",
                                           stop_actions=stops.actions())


@pytest.mark.asyncio
async def test_a_direct_run_stops_only_its_own_turn(db, auth_user):
    root, stops = await _root(db, auth_user.id, status="running"), _RecordedStops()
    await _stop(db, root, auth_user.id, stops)
    assert stops.calls == [("stop_turn", root.id)]


@pytest.mark.asyncio
@pytest.mark.parametrize("root_status", ["running", "active"])
async def test_children_are_cancelled_before_a_running_root_turn(db, auth_user, root_status):
    root, stops = await _root(db, auth_user.id, status=root_status, child_state=STATE_RUNNING), _RecordedStops()
    contract = await _stop(db, root, auth_user.id, stops)
    expected = [("cancel_children", root.id, auth_user.id, None)]
    if root_status == "running":
        expected.append(("stop_turn", root.id))
    assert stops.calls == expected
    assert contract.aggregate_status == "cancelled"


@pytest.mark.asyncio
async def test_a_session_that_cannot_stop_runs_no_stop_action(db, auth_user):
    root, stops = await _root(db, auth_user.id, status="active", child_state=STATE_CANCELLED), _RecordedStops()
    with pytest.raises(HTTPException) as refused:
        await _stop(db, root, auth_user.id, stops)
    assert refused.value.status_code == 409
    assert stops.calls == []
