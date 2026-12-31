"""A downgrade that would drop stored data is refused before any DDL; without such data it loses nothing."""

from __future__ import annotations

import asyncio
import io
import sqlite3
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from tests.alembic_model_parity_support import (
    DIALECTS,
    alembic_config,
    alembic_version,
    migrate,
    migrated_database,
    requires_postgres,
    schema_snapshot,
)
from tests.support.alembic_upgrade_support import insert_row

USER, WORKSPACE = "user-0001", "workspace-0001"
REFUSED = "Downgrade refused"


@dataclass(frozen=True)
class Case:
    revision: str
    previous: str
    table: str
    store: Callable[[Connection], object]


def _store_owner(connection: Connection) -> None:
    connection.execute(sa.text("UPDATE agent_chain_runs SET owner_process_id = 'process-0001'"))


def _store_origin(connection: Connection) -> None:
    connection.execute(sa.text(f"UPDATE engineering_knowledge_pack_versions SET origin_workspace_id = '{WORKSPACE}'"))


def _store_entry(connection: Connection) -> None:
    insert_row(connection, "workspace_integration_entries", id="entry-0001", workspace_id=WORKSPACE,
               integration_key="demo.integration", enabled=True, manifest_digest="a" * 64, version="1.0.0",
               settings_json={}, capabilities_json=[], permissions_json=[], revision=1,
               updated_at=sa.func.now(), updated_by=USER)


def _store_correction(connection: Connection) -> None:
    insert_row(connection, "sessions", id="session-0001", user_id=USER, project_id=WORKSPACE, sub_agent_depth=0,
               recovery_policy="manual_resume", origin="chat")
    insert_row(connection, "messages", id="message-0001", session_id="session-0001", role="assistant",
               content="A generic answer.")
    insert_row(connection, "knowledge_answer_corrections", id="correction-0001", project_id=WORKSPACE,
               message_id="message-0001", user_id=USER, quote="A generic answer", correction="A better answer",
               evidence_key=f"{'a' * 32}:1", answer_hash="b" * 64, fingerprint="c" * 64, state="draft",
               created_at=sa.func.now())


def _store_verification(connection: Connection) -> None:
    _store_correction(connection)
    insert_row(connection, "knowledge_verifications", case_id="correction-0001", project_id=WORKSPACE,
               verified_key=f"{'a' * 32}:1", retired=False, version="1", reviewed_at=sa.func.now())


CASES = [
    Case("a0036verification", "a0035answer_corrections", "knowledge_verifications", _store_verification),
    Case("a0032agent_chain_owner", "a0031work_external_actions", "agent_chain_runs", _store_owner),
    Case("a0033pack_draft_workspace", "a0032agent_chain_owner", "engineering_knowledge_pack_versions", _store_origin),
    Case("a0034integration_catalog", "a0033pack_draft_workspace", "workspace_integration_entries", _store_entry),
    Case("a0035answer_corrections", "a0034integration_catalog", "knowledge_answer_corrections", _store_correction),
]
each_case = pytest.mark.parametrize("case", CASES, ids=lambda case: case.revision)
each_dialect = pytest.mark.parametrize("dialect", DIALECTS)


def _seed(connection: Connection) -> None:
    # Rows as they were before the revisions: no owner process, no origin Workspace, no catalog entry.
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")
    insert_row(connection, "agent_chain_templates", id="template-0001", name="demo chain", created_by=USER,
               steps_json=[], is_active=True)
    insert_row(connection, "agent_chain_runs", id="run-0001", template_id="template-0001", started_by=USER,
               status="completed", input_payload={}, output_payload={}, step_results=[])
    insert_row(connection, "engineering_knowledge_packs", id="pack-0001", key="demo-pack", name="Demo",
               stack_key="demo", lifecycle_status="active", is_active=True)
    insert_row(connection, "engineering_knowledge_pack_versions", id="version-0001", pack_id="pack-0001", version=1,
               status="draft", quality_status="passed", created_by_user_id=USER)


def _state(connection: Connection, table: str) -> tuple:
    rows = [tuple(row) for row in connection.execute(sa.text(f"SELECT * FROM {table}"))]
    return alembic_version(connection), schema_snapshot(connection), rows


def _kept_ids(connection: Connection) -> list[str]:
    return [connection.scalar(sa.text(f"SELECT id FROM {table}"))
            for table in ("agent_chain_runs", "engineering_knowledge_pack_versions")]


@each_dialect
@each_case
def test_stored_data_refuses_the_downgrade_and_nothing_changes(case: Case, dialect: str, tmp_path, monkeypatch) -> None:
    with migrated_database(dialect, tmp_path, revision=case.revision) as database:
        database.run(_seed)
        database.run(case.store)
        before = database.run(lambda connection: _state(connection, case.table))
        assert before[0] == case.revision and len(before[2]) == 1
        with pytest.raises((RuntimeError, DBAPIError), match=REFUSED):
            database.migrate(monkeypatch, revision=case.previous, down=True)
        assert database.run(lambda connection: _state(connection, case.table)) == before


@each_dialect
@each_case
def test_without_stored_data_the_round_trip_is_lossless(case: Case, dialect: str, tmp_path, monkeypatch) -> None:
    with migrated_database(dialect, tmp_path, revision=case.revision) as database:
        database.run(_seed)
        before = database.run(schema_snapshot)
        database.migrate(monkeypatch, revision=case.previous, down=True)
        assert database.run(alembic_version) == case.previous
        assert database.run(schema_snapshot) != before
        assert database.run(_kept_ids) == ["run-0001", "version-0001"]
        database.migrate(monkeypatch, revision=case.revision)
        assert database.run(schema_snapshot) == before


@each_case
def test_no_sqlite_writer_gets_between_the_check_and_the_drop(case: Case, tmp_path, monkeypatch) -> None:
    with migrated_database("sqlite", tmp_path, revision=case.revision) as database:
        path = make_url(database.url).database
        outcomes: list[str] = []

        def rival_write(_connection, _cursor, statement, *_rest) -> None:
            if statement.split()[0] not in ("ALTER", "DROP"):
                return
            rival = sqlite3.connect(path, timeout=0)
            try:
                rival.execute("BEGIN IMMEDIATE")
                outcomes.append("written")
            except sqlite3.OperationalError as error:
                outcomes.append(str(error))
            finally:
                rival.close()

        event.listen(Engine, "before_cursor_execute", rival_write)
        try:
            database.migrate(monkeypatch, revision=case.previous, down=True)
        finally:
            event.remove(Engine, "before_cursor_execute", rival_write)
        assert set(outcomes) == {"database is locked"}


@requires_postgres
@each_case
def test_a_postgres_write_in_flight_is_waited_for_and_refuses(case: Case, tmp_path) -> None:
    with migrated_database("postgresql", tmp_path, revision=case.revision) as database:
        database.run(_seed)
        asyncio.run(_downgrade_during_a_write(database.url, case))
        version, _schema, rows = database.run(lambda connection: _state(connection, case.table))
        assert version == case.revision and len(rows) == 1


async def _downgrade_during_a_write(url: str, case: Case) -> None:
    waiting = sa.text(
        "SELECT count(*) FROM pg_locks WHERE locktype = 'relation' AND NOT granted"
        f" AND relation = '{case.table}'::regclass AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
    )

    def downgrade() -> None:
        with pytest.MonkeyPatch.context() as patch:
            migrate(url, patch, revision=case.previous, down=True)

    engine = create_async_engine(url)
    try:
        async with engine.begin() as writer:
            await writer.run_sync(case.store)
            task = asyncio.create_task(asyncio.to_thread(downgrade))
            blocked = 0
            for _ in range(600):
                blocked = await writer.scalar(waiting)
                if blocked or task.done():
                    break
                await asyncio.sleep(0.05)
            assert blocked == 1, "the downgrade did not wait for the open write"
        with pytest.raises(DBAPIError, match=REFUSED):
            await asyncio.wait_for(task, 30)
    finally:
        await engine.dispose()


def _render_downgrade(case: Case, url: str, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DATABASE_URL", url)
    config, rendered = alembic_config(url), io.StringIO()
    config.output_buffer = rendered
    with redirect_stdout(rendered):
        command.downgrade(config, f"{case.revision}:{case.previous}", sql=True)
    return rendered.getvalue()


@each_case
def test_the_postgres_script_locks_then_checks_then_drops_in_one_transaction(case: Case, monkeypatch) -> None:
    # Rendered without a server: this order is also what an online PostgreSQL downgrade executes.
    sql = _render_downgrade(case, "postgresql+asyncpg://unused@localhost/unused", monkeypatch)
    steps = ["BEGIN;", f"LOCK TABLE {case.table} IN ACCESS EXCLUSIVE MODE;",
             "current_setting('transaction_isolation')", f"RAISE EXCEPTION '{REFUSED}",
             "DROP ", "COMMIT;"]
    positions = [sql.find(step) for step in steps]
    assert -1 not in positions and positions == sorted(positions), sql


@each_case
def test_an_offline_sqlite_script_is_refused(case: Case, tmp_path: Path, monkeypatch) -> None:
    with pytest.raises(RuntimeError, match=REFUSED):
        _render_downgrade(case, f"sqlite+aiosqlite:///{tmp_path / 'unused.db'}", monkeypatch)


def test_sqlite_refusal_rolls_back_the_whole_revision_range(tmp_path, monkeypatch):
    # The empty catalog would otherwise be dropped and committed before the draft guard runs.
    with migrated_database("sqlite", tmp_path, revision="a0036verification") as database:
        database.run(_seed)
        database.run(_store_origin)
        before = database.run(lambda connection: _state(connection, "engineering_knowledge_pack_versions"))
        with pytest.raises(RuntimeError, match=REFUSED):
            database.migrate(monkeypatch, revision="a0032agent_chain_owner", down=True)
        assert database.run(lambda connection: _state(connection, "engineering_knowledge_pack_versions")) == before
