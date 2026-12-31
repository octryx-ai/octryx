"""The index probe is read-only, bounded, and reports only a status and an observation time."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from octryx_code_intelligence import delivery_postgres

from app.services.code_intelligence.delivery_postgres import check_index

SECRET = "postgresql://operator:hunter2@db.internal/app"
REQUEST = {
    "schema": "public",
    "table": "documents",
    "index": "ix_documents_owner_title",
    "columns": ["owner_id", "title"],
    "opclasses": ["int8_ops", "text_pattern_ops"],
}


def catalog_row(**changes) -> dict:
    return {
        "is_valid": True,
        "is_ready": True,
        "is_live": True,
        "is_btree": True,
        "is_partial": False,
        "has_included_columns": False,
        "key_columns": ["owner_id", "title"],
        "key_opclasses": ["int8_ops", "text_pattern_ops"],
        **changes,
    }


class FakeTransaction:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> None:
        self.connection.fail_at("begin")
        self.connection.events.append("begin")

    async def __aexit__(self, *exc_info) -> None:
        self.connection.events.append("end")
        self.connection.ended_at = datetime.now(UTC)
        self.connection.fail_at("end")


class FakeConnection:
    def __init__(self, row=None, *, failing=None, error=None, delay=0.0, in_transaction=False) -> None:
        self.row, self.failing, self.error = row, failing, error
        self.delay, self.in_transaction = delay, in_transaction
        self.events: list[str] = []
        self.transaction_options: list[dict] = []
        self.queries: list[tuple] = []
        self.ended_at: datetime | None = None

    def fail_at(self, step: str) -> None:
        if self.failing == step:
            raise self.error or RuntimeError(SECRET)

    def is_in_transaction(self) -> bool:
        return self.in_transaction

    def transaction(self, **options) -> FakeTransaction:
        self.transaction_options.append(options)
        return FakeTransaction(self)

    async def execute(self, sql: str) -> None:
        self.fail_at("execute")
        self.events.append(sql)

    async def fetchrow(self, sql: str, *args):
        self.fail_at("fetchrow")
        self.events.append("fetchrow")
        self.queries.append((sql, args))
        await asyncio.sleep(self.delay)
        return self.row


async def probe(connection: FakeConnection, **changes) -> str:
    # Run the probe and check the output contract that holds for every status.
    before = datetime.now(UTC)
    result = await check_index(connection, **{**REQUEST, **changes})
    assert set(result) == {"status", "observed_at"}
    observed = datetime.fromisoformat(result["observed_at"])
    assert observed.utcoffset() == timedelta(0)
    assert (connection.ended_at or before) <= observed <= datetime.now(UTC)
    return result["status"]


@pytest.mark.asyncio
async def test_matching_index_passes() -> None:
    assert await probe(FakeConnection(catalog_row())) == "passed"


@pytest.mark.asyncio
async def test_absent_index_fails() -> None:
    assert await probe(FakeConnection(None)) == "failed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changes",
    [
        {"is_valid": False},
        {"is_ready": False},
        {"is_live": False},
        {"is_btree": False},
        {"is_partial": True},
        {"has_included_columns": True},
        {"key_columns": ["owner_id", "body"]},
        {"key_columns": ["title", "owner_id"]},
        {"key_columns": ["owner_id", None]},
        {"key_columns": ["owner_id"], "key_opclasses": ["int8_ops"]},
        {"key_columns": ["owner_id", "title", "id"], "key_opclasses": ["int8_ops", "text_pattern_ops", "int8_ops"]},
        {"key_opclasses": ["int8_ops", "text_ops"]},
        {"key_opclasses": ["text_pattern_ops", "int8_ops"]},
    ],
)
async def test_structural_difference_fails(changes: dict) -> None:
    assert await probe(FakeConnection(catalog_row(**changes))) == "failed"


@pytest.mark.asyncio
@pytest.mark.parametrize("row", [{}, catalog_row(is_valid=None), catalog_row(key_columns=None)])
async def test_unusable_catalog_answer_is_unknown(row: dict) -> None:
    assert await probe(FakeConnection(row)) == "unknown"


@pytest.mark.asyncio
async def test_check_runs_in_a_bounded_read_only_transaction() -> None:
    connection = FakeConnection(catalog_row())
    await probe(connection)
    assert connection.transaction_options == [{"readonly": True}]
    assert connection.events == [
        "begin",
        "SET LOCAL search_path = pg_catalog",
        "SET LOCAL statement_timeout = '5s'",
        "SET LOCAL lock_timeout = '2s'",
        "fetchrow",
        "end",
    ]


@pytest.mark.asyncio
async def test_names_are_bound_and_never_become_sql() -> None:
    hostile = 'x"; DROP TABLE documents; --'
    connection = FakeConnection(None)
    names = {"schema": hostile, "table": hostile, "index": hostile}
    assert await probe(connection, **names, columns=[hostile], opclasses=[hostile]) == "failed"
    assert connection.queries == [(delivery_postgres._INDEX_SQL, (hostile, hostile, hostile))]
    assert not any(hostile in event for event in connection.events)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changes",
    [
        {"schema": ""},
        {"table": None},
        {"index": "i" * 64},
        {"index": "\u00e9" * 32},
        {"index": "bad\0name"},
        {"index": "\ud800"},
        {"columns": [], "opclasses": []},
        {"columns": ["owner_id"]},
        {"columns": "ab", "opclasses": "cd"},
        {"columns": ["owner_id", 7]},
        {"opclasses": ["int8_ops", ""]},
        {"columns": ["c"] * 33, "opclasses": ["int8_ops"] * 33},
    ],
)
async def test_invalid_request_is_unknown_without_database_access(changes: dict) -> None:
    connection = FakeConnection(catalog_row())
    assert await probe(connection, **changes) == "unknown"
    assert connection.transaction_options == []
    assert connection.events == []


@pytest.mark.asyncio
async def test_open_transaction_is_unknown_without_a_query() -> None:
    connection = FakeConnection(catalog_row(), in_transaction=True)
    assert await probe(connection) == "unknown"
    assert connection.transaction_options == []
    assert connection.events == []


@pytest.mark.asyncio
@pytest.mark.parametrize("step", ["begin", "execute", "fetchrow", "end"])
async def test_database_error_is_unknown_and_leaks_nothing(
    step: str, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str],
) -> None:
    assert await probe(FakeConnection(catalog_row(), failing=step)) == "unknown"
    output = capsys.readouterr()
    assert "hunter2" not in caplog.text + output.out + output.err


@pytest.mark.asyncio
async def test_slow_check_is_unknown_and_closes_the_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(delivery_postgres, "_TOTAL_TIMEOUT_SECONDS", 0.01)
    connection = FakeConnection(catalog_row(), delay=30)
    assert await probe(connection) == "unknown"
    assert connection.events[-1] == "end"


@pytest.mark.asyncio
async def test_task_cancellation_propagates() -> None:
    connection = FakeConnection(failing="fetchrow", error=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await check_index(connection, **REQUEST)
    assert connection.events[-1] == "end"
