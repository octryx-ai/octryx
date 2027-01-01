"""The lease clock is the database's own and fails closed with the error its callers always got."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.database_time import database_now
from app.evidence_errors import EvidenceLedgerContractError
from app.services.knowledge.ledger import errors
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.time_utils import utc_now


class _Database:
    def __init__(self, dialect: str, reading: object = None) -> None:
        self._bind = SimpleNamespace(dialect=SimpleNamespace(name=dialect))
        self._reading = reading
        self.statements: list[str] = []

    def get_bind(self) -> SimpleNamespace:
        return self._bind

    async def scalar(self, statement) -> object:
        self.statements.append(str(statement.compile(dialect=postgresql.dialect(),
                                                     compile_kwargs={"literal_binds": True})))
        return self._reading


@pytest.mark.asyncio
async def test_sqlite_answers_naive_utc_of_this_process(db):
    before = utc_now()
    reading = await database_now(db)
    assert before <= reading <= utc_now()
    assert reading.tzinfo is None


@pytest.mark.asyncio
async def test_postgres_reads_the_wall_clock_not_the_transaction_start():
    now = datetime(2026, 1, 2, 3, 4, 5)
    database = _Database("postgresql", now)
    assert await database_now(database) == now
    assert database.statements == ["SELECT timezone('UTC', clock_timestamp()) AS timezone_1"]


@pytest.mark.parametrize("reading", [None, "2026-01-02", datetime(2026, 1, 2, tzinfo=UTC)])
@pytest.mark.asyncio
async def test_an_unexpected_reading_is_refused(reading):
    with pytest.raises(EvidenceLedgerContractError):
        await database_now(_Database("postgresql", reading))


@pytest.mark.parametrize("dialect", ["mysql", "", None])
@pytest.mark.asyncio
async def test_an_unknown_dialect_is_refused(dialect):
    with pytest.raises(EvidenceLedgerContractError):
        await database_now(_Database(dialect))


@pytest.mark.asyncio
async def test_a_lease_renewal_still_fails_with_the_ledgers_own_contract_error():
    with pytest.raises(errors.EvidenceLedgerContractError):
        await renew_process_lease(_Database("mysql"))
