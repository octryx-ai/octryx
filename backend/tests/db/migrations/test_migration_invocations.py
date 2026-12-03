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

PREVIOUS_REVISION = "a0020workspace_integrations"
USER, PRINCIPAL, WORKSPACE, INTEGRATION = "user-0001", "user-0002", "workspace-0001", "integration-0001"
CREATED = datetime(2026, 11, 1, 9, 0)


def _seed(connection: Connection) -> None:
    for user_id, name in ((USER, "demo-owner"), (PRINCIPAL, "integration-demo")):
        insert_row(connection, "users", id=user_id, username=name, email=f"{name}@example.invalid",
                   password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")
    insert_row(connection, "workspace_integrations", id=INTEGRATION, project_id=WORKSPACE,
               principal_user_id=PRINCIPAL, name="Order portal", scopes=json.dumps(["sessions:read"]),
               created_by_user_id=USER, created_at=CREATED, updated_at=CREATED)


def _integration(connection: Connection) -> dict:
    return dict(connection.execute(sa.text("SELECT * FROM workspace_integrations WHERE id = :id"),
                                   {"id": INTEGRATION}).mappings().one())


def _invocation_columns(connection: Connection) -> set[str]:
    return {column["name"] for column in inspect(connection).get_columns("invocations")}


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-a0020"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_an_existing_integration_has_no_callbacks_and_no_cost_cap(upgraded: ScratchDatabase) -> None:
    integration = upgraded.run(_integration)
    hosts = integration["callback_hosts"]
    assert (json.loads(hosts) if isinstance(hosts, str) else hosts) == []
    assert integration["callback_secret_encrypted"] is None and integration["daily_cost_cap_usd"] is None


def test_the_invocations_table_exists(upgraded: ScratchDatabase) -> None:
    assert "invocations" in upgraded.run(table_names)
    assert {"target_kind", "target_key", "input", "idempotency_key", "status", "callback_url",
            "callback_state"} <= upgraded.run(_invocation_columns)
