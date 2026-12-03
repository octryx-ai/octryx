from __future__ import annotations

import datetime as dt
from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

PREVIOUS_REVISION = "a0026team_agent_checks"
NOW = dt.datetime(2026, 11, 1, 12, 0)
WORKSPACE, USER, LEAD, HELPER = "workspace-0001", "user-0001", "worker-0001", "worker-0002"
ROOT, DELEGATED = "session-0001", "session-0002"


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="upgrade-user", email="upgrade@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="private")
    for worker, role in ((LEAD, "Lead"), (HELPER, "Helper")):
        insert_row(connection, "agent_workers", id=worker, project_id=WORKSPACE, name=f"demo-{role.lower()}",
                   role=role, schedule_type="always_on", timezone="UTC", autonomy_level="supervised",
                   trust_score=0.5, total_tasks_completed=0, total_incidents_resolved=0, is_active=True)
    for session, parent in ((ROOT, None), (DELEGATED, ROOT)):
        insert_row(connection, "sessions", id=session, user_id=USER, project_id=WORKSPACE, agent_type="diagnosis",
                   status="active", origin="chat", sub_agent_depth=1 if parent else 0, parent_session_id=parent,
                   recovery_policy="manual_resume", metadata={})
    insert_row(connection, "worker_delegations", id="delegation-0001", project_id=WORKSPACE, from_worker_id=LEAD,
               to_worker_id=HELPER, source_session_id=ROOT, delegated_session_id=DELEGATED, priority=3,
               requested_action="investigate", auto_selected=False, status="pending", created_at=NOW)


def _sessions(connection: Connection) -> list[tuple[str, str | None]]:
    rows = connection.execute(sa.text("SELECT id, parent_session_id FROM sessions ORDER BY id"))
    return [tuple(row) for row in rows]


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-worker-delegations"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_the_delegation_table_is_gone_and_its_sessions_stay(upgraded: ScratchDatabase) -> None:
    assert "worker_delegations" not in upgraded.run(table_names)
    assert upgraded.run(_sessions) == [(ROOT, None), (DELEGATED, ROOT)]
