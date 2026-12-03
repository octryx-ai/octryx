from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

PREVIOUS_REVISION = "a0024team_facts"
USER, WORKSPACE, TEAM = "user-0001", "workspace-0001", "team-0001"
ROW = {"key": "prices-in-cents", "version": 1, "name": "Prices in cents", "rule": "Money amounts are integer cents.",
       "scope": {}, "severity": "warning", "state": "proposed", "enabled": True, "author": {}, "edits": [],
       "created_at": datetime(2026, 12, 1, 10), "updated_at": datetime(2026, 12, 1, 10)}


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")
    insert_row(connection, "teams", id=TEAM, name="demo-team", created_by=USER)


def _columns(table: str):
    def read(connection: Connection) -> set[str]:
        return {column["name"] for column in inspect(connection).get_columns(table)}
    return read


def _one_version_each(connection: Connection) -> list[bool]:
    refused = []
    for table, owner in (("agent_checks", {"workspace_id": WORKSPACE}), ("team_agent_checks", {"team_id": TEAM})):
        insert_row(connection, table, id=f"{table}-1", **owner, **ROW)
        try:
            with connection.begin_nested():
                insert_row(connection, table, id=f"{table}-2", **owner, **ROW)
            refused.append(False)
        except sa.exc.IntegrityError:
            refused.append(True)
    return refused


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-agent-checks"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_both_check_tables_exist_with_their_columns(upgraded: ScratchDatabase) -> None:
    assert {"agent_checks", "team_agent_checks"} <= upgraded.run(table_names)
    shared = {"key", "version", "name", "rule", "scope", "severity", "state", "enabled", "author", "edits", "decision"}
    assert shared | {"workspace_id"} <= upgraded.run(_columns("agent_checks"))
    assert shared | {"team_id"} <= upgraded.run(_columns("team_agent_checks"))


def test_a_version_number_is_taken_once_per_check(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(_one_version_each) == [True, True]
