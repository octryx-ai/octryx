from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

PREVIOUS_REVISION = "a0021invocations"
USER, WORKSPACE = "user-0001", "workspace-0001"


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")


def _columns(connection: Connection) -> set[str]:
    return {column["name"] for column in inspect(connection).get_columns("flow_post_targets")}


def _targets(connection: Connection) -> int:
    return connection.execute(sa.text("SELECT COUNT(*) FROM flow_post_targets")).scalar_one()


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-post-targets"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_the_post_targets_table_starts_empty(upgraded: ScratchDatabase) -> None:
    assert "flow_post_targets" in upgraded.run(table_names)
    assert upgraded.run(_targets) == 0
    assert {"project_id", "reference", "owner_user_id", "classification_ceiling", "deleted_at"} <= upgraded.run(
        _columns)
