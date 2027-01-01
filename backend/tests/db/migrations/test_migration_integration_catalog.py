from __future__ import annotations

import io
from collections.abc import Iterator
from contextlib import redirect_stdout

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from alembic import command
from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_config, schema_drift
from tests.support.alembic_upgrade_support import insert_row, table_names, upgraded_database

REVISION, PREVIOUS_REVISION = "a0034integration_catalog", "a0033pack_draft_workspace"
TABLE = "workspace_integration_entries"
USER, WORKSPACE, KEY = "user-0001", "workspace-0001", "octryx.conflict-markers"


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")


def _entry(connection: Connection, entry_id: str) -> None:
    insert_row(connection, TABLE, id=entry_id, workspace_id=WORKSPACE, integration_key=KEY, enabled=True,
               manifest_digest="a" * 64, version="1.0.0", settings_json={}, capabilities_json=["review.check"],
               permissions_json=[], revision=1,
               updated_at=sa.func.now(), updated_by=USER)


@pytest.fixture(params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path, _seed, revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_adds_an_empty_table_that_matches_the_model(upgraded: ScratchDatabase) -> None:
    count = sa.text(f"SELECT count(*) FROM {TABLE}")
    assert upgraded.run(lambda connection: connection.execute(count).scalar_one()) == 0
    assert [key for key in upgraded.run(schema_drift) if TABLE in key] == []


def test_a_workspace_has_one_entry_per_integration(upgraded: ScratchDatabase) -> None:
    upgraded.run(lambda connection: _entry(connection, "entry-0001"))
    with pytest.raises(IntegrityError):
        upgraded.run(lambda connection: _entry(connection, "entry-0002"))


def test_entries_go_with_their_workspace_and_outlive_their_editor(upgraded: ScratchDatabase) -> None:
    rules = upgraded.run(lambda connection: {
        key["constrained_columns"][0]: (key["referred_table"], key["options"].get("ondelete"))
        for key in inspect(connection).get_foreign_keys(TABLE)})
    assert rules == {"workspace_id": ("projects", "CASCADE"), "updated_by": ("users", "SET NULL")}


def test_the_downgrade_removes_only_the_new_table(upgraded: ScratchDatabase, monkeypatch) -> None:
    # Compare adjacent revisions so later migrations cannot change the table delta.
    upgraded.migrate(monkeypatch, revision=REVISION, down=True)
    before = upgraded.run(table_names)
    upgraded.migrate(monkeypatch, revision=PREVIOUS_REVISION, down=True)
    assert TABLE in before
    assert upgraded.run(table_names) == before - {TABLE}
    upgraded.migrate(monkeypatch, revision=REVISION)
    assert upgraded.run(table_names) == before


def test_postgresql_gets_plain_create_and_drop_statements(monkeypatch) -> None:
    # Rendered without a server, so the PostgreSQL statements are checked where none is available.
    url = "postgresql+asyncpg://unused@localhost/unused"
    monkeypatch.setenv("DATABASE_URL", url)
    config, rendered = alembic_config(url), io.StringIO()
    config.output_buffer = rendered
    with redirect_stdout(rendered):
        command.upgrade(config, f"{PREVIOUS_REVISION}:{REVISION}", sql=True)
        command.downgrade(config, f"{REVISION}:{PREVIOUS_REVISION}", sql=True)
    sql = rendered.getvalue()
    assert f"CREATE TABLE {TABLE}" in sql and f"DROP TABLE {TABLE}" in sql
    assert "ON DELETE CASCADE" in sql and "ON DELETE SET NULL" in sql
