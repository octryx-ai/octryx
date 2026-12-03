from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

PREVIOUS_REVISION = "a0029trigger_events"
USER, WORKSPACE = "user-0001", "workspace-0001"


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")
    insert_row(connection, "trigger_events", id="event-0001", project_id=WORKSPACE, type="work_item.created",
               source="jira", occurred_at=sa.func.now(), subject_kind="work_item", subject_id="item-0001",
               dedupe_key="work_item:item-0001:created", data={}, external=False, bulk=False,
               created_at=sa.func.now())


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-source-watches"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head_and_keeps_the_outbox(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()
    audience = upgraded.run(lambda connection: connection.execute(sa.text(
        "SELECT audience FROM trigger_events WHERE id = 'event-0001'")).scalar_one())
    assert audience is None  # an event written before watches reaches every matching flow


def test_one_watch_per_author_and_source(upgraded: ScratchDatabase) -> None:
    assert "source_watches" in upgraded.run(table_names)
    unique = upgraded.run(lambda connection: {constraint["name"]: constraint["column_names"]
                                              for constraint in inspect(connection).get_unique_constraints(
                                                  "source_watches")})
    assert unique == {"uq_source_watches_source": ["project_id", "source_key", "owner_id"]}
