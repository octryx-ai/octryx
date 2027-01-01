"""Read-only PostgreSQL catalog probe for one declared btree index.

A pass is a necessary structural postcondition only. It never proves that a migration, release or
business outcome succeeded. The infrastructure operator supplies the connection; callers supply
names that are bound as parameters and never become SQL.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

__all__ = ["CatalogConnection", "check_index"]

Status = Literal["passed", "failed", "unknown"]

_TOTAL_TIMEOUT_SECONDS = 10.0
_MAX_IDENTIFIER_BYTES = 63
_MAX_KEY_COLUMNS = 32

# Transaction-local, so the operator's session settings are restored when the probe ends.
_SETTINGS_SQL = (
    "SET LOCAL search_path = pg_catalog",
    "SET LOCAL statement_timeout = '5s'",
    "SET LOCAL lock_timeout = '2s'",
)

# The text casts prevent PostgreSQL from silently truncating a long identifier to a matching name.
# An expression key has no attribute, so it yields a NULL column and cannot match a declared name.
_INDEX_SQL = """
SELECT
    i.indisvalid AS is_valid,
    i.indisready AS is_ready,
    i.indislive AS is_live,
    am.amname = 'btree' AS is_btree,
    i.indpred IS NOT NULL AS is_partial,
    i.indnatts > i.indnkeyatts AS has_included_columns,
    ARRAY(
        SELECT a.attname::text
        FROM pg_catalog.generate_series(0, i.indnkeyatts - 1) AS k(pos)
        LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = i.indkey[k.pos]
        ORDER BY k.pos
    ) AS key_columns,
    ARRAY(
        SELECT o.opcname::text
        FROM pg_catalog.generate_series(0, i.indnkeyatts - 1) AS k(pos)
        LEFT JOIN pg_catalog.pg_opclass o ON o.oid = i.indclass[k.pos]
        ORDER BY k.pos
    ) AS key_opclasses
FROM pg_catalog.pg_index i
JOIN pg_catalog.pg_class ic ON ic.oid = i.indexrelid
JOIN pg_catalog.pg_class t ON t.oid = i.indrelid
JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace AND n.oid = ic.relnamespace
JOIN pg_catalog.pg_am am ON am.oid = ic.relam
WHERE n.nspname::text = $1::text AND t.relname::text = $2::text AND ic.relname::text = $3::text
"""

_EXPECTED_FLAGS = {
    "is_valid": True,
    "is_ready": True,
    "is_live": True,
    "is_btree": True,
    "is_partial": False,
    "has_included_columns": False,
}


class CatalogConnection(Protocol):
    """The part of an asyncpg connection the probe uses. The operator installs and opens the driver."""

    def is_in_transaction(self) -> bool: ...

    def transaction(self, *, readonly: bool) -> AbstractAsyncContextManager[Any]: ...

    async def execute(self, query: str) -> Any: ...

    async def fetchrow(self, query: str, *args: object) -> Mapping[str, Any] | None: ...


def _is_identifier(value: object) -> bool:
    return isinstance(value, str) and "\0" not in value and 0 < len(value.encode()) <= _MAX_IDENTIFIER_BYTES


def _is_valid_request(names: tuple[object, ...], columns: object, opclasses: object) -> bool:
    if not isinstance(columns, list) or not isinstance(opclasses, list):
        return False
    if not 0 < len(columns) <= _MAX_KEY_COLUMNS or len(columns) != len(opclasses):
        return False
    return all(_is_identifier(value) for value in (*names, *columns, *opclasses))


def _evaluate(row: Mapping[str, Any] | None, columns: list[str], opclasses: list[str]) -> Status:
    if row is None:
        return "failed"
    flags = {name: row[name] for name in _EXPECTED_FLAGS}
    key_columns, key_opclasses = row["key_columns"], row["key_opclasses"]
    if not all(isinstance(value, bool) for value in flags.values()):
        return "unknown"
    if not isinstance(key_columns, list) or not isinstance(key_opclasses, list):
        return "unknown"
    matches = flags == _EXPECTED_FLAGS and key_columns == columns and key_opclasses == opclasses
    return "passed" if matches else "failed"


async def _probe(
    connection: CatalogConnection, names: tuple[str, str, str], columns: list[str], opclasses: list[str],
) -> Status:
    if not _is_valid_request(names, columns, opclasses):
        return "unknown"
    # A nested transaction is only a savepoint: it would not be read-only and could see uncommitted state.
    if connection.is_in_transaction():
        return "unknown"
    async with asyncio.timeout(_TOTAL_TIMEOUT_SECONDS):
        async with connection.transaction(readonly=True):
            for statement in _SETTINGS_SQL:
                await connection.execute(statement)
            row = await connection.fetchrow(_INDEX_SQL, *names)
    return _evaluate(row, columns, opclasses)


async def check_index(
    connection: CatalogConnection,
    *,
    schema: str,
    table: str,
    index: str,
    columns: list[str],
    opclasses: list[str],
) -> dict[str, str]:
    """Check that a live, valid, ready, non-partial btree index has exactly these ordered keys.

    ``columns`` and ``opclasses`` are parallel lists of unqualified catalog names. ``failed`` means the
    catalog was read and the index is absent or different; ``unknown`` means no conclusion was possible,
    including for an invalid request. Uniqueness, collation and sort direction are not checked. Database
    errors are discarded because they can carry connection details; task cancellation still propagates.
    """
    status: Status
    try:
        status = await _probe(connection, (schema, table, index), columns, opclasses)
    except Exception:  # A driver error can carry connection details, so only the unknown status is reported.
        status = "unknown"
    return {"status": status, "observed_at": datetime.now(UTC).isoformat()}
