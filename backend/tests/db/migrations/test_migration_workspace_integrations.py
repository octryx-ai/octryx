from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

PREVIOUS_REVISION = "a0019gateway_refusal"
USER, WORKSPACE, KEY = "user-0001", "workspace-0001", "key-0001"
CREATED = datetime(2026, 11, 1, 9, 0)


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")
    insert_row(connection, "api_keys", id=KEY, user_id=USER, project_id=WORKSPACE, key_hash="0" * 64,
               key_prefix="oek_synthet", name="ci", scopes=json.dumps(["sessions:read"]), created_at=CREATED,
               updated_at=CREATED)


def _key(connection: Connection) -> dict:
    return dict(connection.execute(sa.text("SELECT * FROM api_keys WHERE id = :id"), {"id": KEY}).mappings().one())


def _integration_columns(connection: Connection) -> set[str]:
    return {column["name"] for column in inspect(connection).get_columns("workspace_integrations")}


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-a0019"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_an_existing_key_stays_a_personal_key(upgraded: ScratchDatabase) -> None:
    key = upgraded.run(_key)
    assert key["integration_id"] is None
    assert key["user_id"] == USER and key["project_id"] == WORKSPACE


def test_the_integrations_table_exists(upgraded: ScratchDatabase) -> None:
    assert "workspace_integrations" in upgraded.run(table_names)
    assert {"id", "project_id", "principal_user_id", "name", "scopes", "created_by_user_id", "created_at",
            "updated_at", "deleted_at"} <= upgraded.run(_integration_columns)
