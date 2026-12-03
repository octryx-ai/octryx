from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

PREVIOUS_REVISION = "a0028content_ner_languages"
USER, WORKSPACE = "user-0001", "workspace-0001"


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")


def _unique(connection: Connection, table: str) -> dict[str, list[str]]:
    return {constraint["name"]: constraint["column_names"]
            for constraint in inspect(connection).get_unique_constraints(table)}


def _event(connection: Connection, event_id: str) -> None:
    insert_row(connection, "trigger_events", id=event_id, project_id=WORKSPACE, type="work_item.created",
               source="jira", occurred_at=sa.func.now(), subject_kind="work_item", subject_id="item-0001",
               dedupe_key="work_item:item-0001:created", data={}, external=False, bulk=False,
               created_at=sa.func.now())


def _duplicate_refused(connection: Connection) -> bool:
    _event(connection, "event-0001")
    try:
        with connection.begin_nested():
            _event(connection, "event-0002")
    except IntegrityError:
        return True
    return False


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-trigger-events"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head_and_keeps_the_workspace(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()
    count = upgraded.run(lambda connection: connection.execute(sa.text(
        "SELECT COUNT(*) FROM projects WHERE id = :id"), {"id": WORKSPACE}).scalar_one())
    assert count == 1


def test_the_outbox_and_its_deliveries_exist_with_their_unique_keys(upgraded: ScratchDatabase) -> None:
    assert {"trigger_events", "trigger_deliveries"} <= upgraded.run(table_names)
    assert upgraded.run(lambda connection: _unique(connection, "trigger_events")) == {
        "uq_trigger_events_dedupe": ["project_id", "dedupe_key"]}
    assert upgraded.run(lambda connection: _unique(connection, "trigger_deliveries")) == {
        "uq_trigger_deliveries_flow_event": ["task_id", "event_id"]}


def test_the_same_change_is_one_event_per_workspace(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(_duplicate_refused)
