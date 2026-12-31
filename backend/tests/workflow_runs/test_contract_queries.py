"""What the contracts below workflow runs answer from the database."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest

from app.models import (
    FlowDefinition,
    FlowDefinitionVersion,
    IdentityGroup,
    Project,
    ProjectGroup,
    Session,
    User,
    UserGroup,
    UserProject,
    WorkflowRun,
    WorkflowRunSession,
)
from app.services.workflow_run_contracts.published_flows import published_phased_flow
from app.services.workflow_run_contracts.session_runs import (
    active_run_for_session,
    latest_run_for_session,
    main_session_id,
)
from app.services.workspace_humans import active_human, workspace_humans
from tests.knowledge_evidence_seed_support import seed_workspace

pytestmark = pytest.mark.asyncio
LINKED = datetime(2026, 1, 1)


async def _user(db, **values) -> User:
    name = f"contract-{uuid.uuid4().hex[:10]}"
    user = User(**{"id": str(uuid.uuid4()), "username": name, "email": f"{name}@example.com", "password_hash": "x",
                   "is_active": True, "account_type": "human", **values})
    db.add(user)
    await db.flush()
    return user


async def _session(db, user: User, workspace: str) -> Session:
    session = Session(id=str(uuid.uuid4()), user_id=user.id, project_id=workspace, origin="chat")
    db.add(session)
    await db.flush()
    return session


async def _run(db, user: User, workspace: str, status: str) -> WorkflowRun:
    run = WorkflowRun(project_id=workspace, workflow_kind="phased", workflow_key="contract", title="Contract",
                      status=status, requested_by=user.id)
    db.add(run)
    await db.flush()
    return run


async def _bind(db, run: WorkflowRun, session: Session, *, day: int, active: bool = True, role: str = "main") -> None:
    db.add(WorkflowRunSession(run_id=run.id, session_id=session.id, role=role, active=active,
                              linked_at=LINKED + timedelta(days=day)))
    await db.flush()


async def test_a_session_follows_its_active_run_and_remembers_the_latest(db):
    workspace, user = await seed_workspace(db), await _user(db)
    session = await _session(db, user, workspace)
    waiting = await _run(db, user, workspace, "waiting")
    finished = await _run(db, user, workspace, "completed")
    await _bind(db, waiting, session, day=1)
    await _bind(db, finished, session, day=2)

    assert (await active_run_for_session(db, session.id)).id == waiting.id
    assert (await latest_run_for_session(db, session.id)).id == finished.id
    assert [await active_run_for_session(db, None), await latest_run_for_session(db, "")] == [None, None]


async def test_an_ended_binding_is_not_the_sessions_active_run(db):
    workspace, user = await seed_workspace(db), await _user(db)
    session = await _session(db, user, workspace)
    run = await _run(db, user, workspace, "running")
    await _bind(db, run, session, day=1, active=False)

    assert await active_run_for_session(db, session.id) is None
    assert (await latest_run_for_session(db, session.id)).id == run.id
    assert await main_session_id(db, run) is None


async def test_the_main_session_is_the_active_main_binding(db):
    workspace, user = await seed_workspace(db), await _user(db)
    run = await _run(db, user, workspace, "running")
    main, other = await _session(db, user, workspace), await _session(db, user, workspace)
    await _bind(db, run, main, day=1)
    await _bind(db, run, other, day=2, role="review")

    assert await main_session_id(db, run) == main.id


async def _flow(db, key: str, workspace: str | None, *, kind: str = "phased", status: str = "published") -> str:
    author = await _user(db)
    flow = FlowDefinition(id=str(uuid.uuid4()), key=key, name=key, project_id=workspace, status=status, is_active=True,
                          created_by=author.id)
    db.add(flow)
    await db.flush()
    version = FlowDefinitionVersion(id=str(uuid.uuid4()), flow_id=flow.id, version=1, status=status,
                                    definition_json={"execution_kind": kind, "nodes": [], "edges": []},
                                    created_by=author.id)
    db.add(version)
    await db.flush()
    flow.current_version_id = version.id
    await db.flush()
    return flow.id


async def test_only_a_published_phased_flow_of_the_scope_is_found(db):
    workspace, foreign = await seed_workspace(db), await seed_workspace(db)
    shared, local, graph, draft = (f"{name}-{uuid.uuid4().hex[:8]}" for name in ("shared", "local", "graph", "draft"))
    shared_id = await _flow(db, shared, None)
    local_id = await _flow(db, local, workspace)
    await _flow(db, graph, None, kind="graph")
    await _flow(db, draft, None, status="draft")

    assert (await published_phased_flow(db, shared, workspace))[0].id == shared_id
    assert (await published_phased_flow(db, local, workspace))[0].id == local_id
    assert await published_phased_flow(db, local, foreign) is None
    assert await published_phased_flow(db, graph, workspace) is None
    assert await published_phased_flow(db, draft, workspace) is None


async def test_workspace_humans_are_its_active_people_by_membership_or_active_group(db):
    workspace, foreign = await seed_workspace(db), await seed_workspace(db)
    direct, outsider = await _user(db), await _user(db)
    grouped, former = await _user(db), await _user(db)
    inactive, service = await _user(db, is_active=False), await _user(db, account_type="service")
    for user, project in ((direct, workspace), (inactive, workspace), (service, workspace), (outsider, foreign)):
        db.add(UserProject(user_id=user.id, project_id=project, role="member"))
    for user, active in ((grouped, True), (former, False)):
        group = IdentityGroup(id=str(uuid.uuid4()), name=f"group-{uuid.uuid4().hex[:8]}", is_active=active)
        db.add(group)
        await db.flush()
        db.add_all([UserGroup(user_id=user.id, group_id=group.id),
                    ProjectGroup(project_id=workspace, group_id=group.id)])
    await db.flush()

    assert {direct.id, grouped.id} == set(await workspace_humans(db, workspace))
    assert await workspace_humans(db, None) == {}
    assert (await active_human(db, direct.id)).id == direct.id
    assert [await active_human(db, user.id) for user in (inactive, service)] == [None, None]
    (await db.get(Project, workspace)).is_active = False
    await db.flush()
    assert await workspace_humans(db, workspace) == {}
