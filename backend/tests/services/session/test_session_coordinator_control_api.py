import uuid

import pytest
from sqlalchemy import select

from app.models import Project, Session
from app.services.session_contracts.child_limits import CHILD_TASK_KEY, ORIGIN_CHILD, STATE_CANCELLED, STATE_RUNNING


@pytest.mark.asyncio
async def test_post_session_coordinator_control_stop_cancels_the_child_sessions(client, auth_headers, db, auth_user):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    root_session = Session(
        id=str(uuid.uuid4()),
        user_id=auth_user.id,
        project_id=project.id,
        status="active",
        metadata_={"title": "Coordinator Root"},
    )
    child_session = Session(
        id=str(uuid.uuid4()),
        user_id=auth_user.id,
        project_id=project.id,
        status="active",
        origin=ORIGIN_CHILD,
        parent_session_id=root_session.id,
        sub_agent_depth=1,
        metadata_={CHILD_TASK_KEY: {"title": "Map the API", "prompt": "p", "state": STATE_RUNNING, "index": 0}},
    )
    db.add_all([root_session, child_session])
    await db.commit()

    response = await client.post(
        f"/api/v1/sessions/{root_session.id}/coordinator-control",
        headers=auth_headers,
        json={"action": "stop"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["contract"]["aggregate_status"] == "cancelled"
    await db.refresh(child_session)
    assert child_session.metadata_[CHILD_TASK_KEY]["state"] == STATE_CANCELLED
