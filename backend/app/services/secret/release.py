"""Release stored secrets that a removed configuration was the last holder of."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Column, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import Base
from ...models import (
    BuiltInToolConfig,
    ConnectorNamedConnection,
    DatabaseConnector,
    RestApiConnection,
    SecretAccessAuditLog,
    SecretRotationLog,
    StoredSecret,
)
from .service import is_secret_ref_field, normalize_secret_ref

SECRET_RELEASED = "deleted"
SECRET_KEPT_STILL_REFERENCED = "kept_still_referenced"
SECRET_NOT_FOUND = "not_found"

_SECRETS_TABLE = "stored_secrets"
_HISTORY_TABLES = frozenset({"secret_rotation_log", "secret_access_audit_log"})
# (model, JSON column attribute): configuration rows that hold ``*_secret_ref`` keys.
_JSON_CONFIG_HOLDERS: tuple[tuple[type, str], ...] = (
    (BuiltInToolConfig, "config"),
    (ConnectorNamedConnection, "config"),
    (DatabaseConnector, "connection_config"),
    (RestApiConnection, "config"),
)


@dataclass(frozen=True, slots=True)
class ExcludedHolder:
    table: str
    row_id: str


@dataclass(slots=True)
class SecretReleaseOutcome:
    deleted: list[dict[str, Any]] = field(default_factory=list)
    kept: list[dict[str, Any]] = field(default_factory=list)
    not_found: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        return {"deleted": list(self.deleted), "kept": list(self.kept), "not_found": list(self.not_found)}


def config_secret_refs(config: dict[str, Any] | None) -> set[str]:
    found: set[str] = set()
    _collect_refs(config or {}, found)
    return found


def _collect_refs(value: Any, found: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and is_secret_ref_field(key):
                secret_id = normalize_secret_ref(item)
                if secret_id:
                    found.add(secret_id)
            else:
                _collect_refs(item, found)
    elif isinstance(value, list):
        for item in value:
            _collect_refs(item, found)


def _reference_columns() -> list[Column]:
    columns: list[Column] = []
    for table in Base.metadata.sorted_tables:
        if table.name == _SECRETS_TABLE or table.name in _HISTORY_TABLES:
            continue
        for column in table.columns:
            points_at_secrets = any(fk.column.table.name == _SECRETS_TABLE for fk in column.foreign_keys)
            named_as_ref = column.name == "secret_ref" or column.name.endswith("_secret_ref")
            if points_at_secrets or named_as_ref:
                columns.append(column)
    return columns


async def find_secret_holders(
    db: AsyncSession,
    secret_ids: Iterable[str],
    *,
    excluded: ExcludedHolder | None = None,
) -> dict[str, set[str]]:
    wanted = {secret_id for secret_id in secret_ids if secret_id}
    holders: dict[str, set[str]] = {}
    if not wanted:
        return holders
    # Every holder counts, in any Workspace: a secret still held by a row the viewer cannot see stays.
    connection = await db.connection()
    for column in _reference_columns():
        rows = await connection.execute(select(column).where(column.in_(sorted(wanted))))
        for (secret_id,) in rows:
            holders.setdefault(str(secret_id), set()).add(column.table.name)
    for model, attribute in _JSON_CONFIG_HOLDERS:
        table_name = model.__tablename__
        table = model.__table__
        rows = await connection.execute(select(table.c.id, table.c[getattr(model, attribute).property.columns[0].name]))
        for row_id, payload in rows:
            if excluded is not None and excluded.table == table_name and excluded.row_id == row_id:
                continue
            for secret_id in config_secret_refs(payload if isinstance(payload, dict) else {}) & wanted:
                holders.setdefault(secret_id, set()).add(table_name)
    return holders


async def release_unreferenced_secrets(
    db: AsyncSession,
    secret_ids: Iterable[str],
    *,
    excluded: ExcludedHolder | None = None,
) -> SecretReleaseOutcome:
    candidates = sorted({secret_id for secret_id in secret_ids if secret_id})
    outcome = SecretReleaseOutcome()
    if not candidates:
        return outcome
    entries = {
        entry.id: entry
        for entry in (await db.execute(select(StoredSecret).where(StoredSecret.id.in_(candidates)))).scalars()
    }
    outcome.not_found = [secret_id for secret_id in candidates if secret_id not in entries]
    holders = await find_secret_holders(db, entries, excluded=excluded)
    releasable: list[str] = []
    for secret_id in sorted(entries):
        entry = entries[secret_id]
        described = {"id": entry.id, "name": entry.name, "field_name": entry.field_name}
        if secret_id in holders:
            outcome.kept.append({**described, "state": SECRET_KEPT_STILL_REFERENCED,
                                 "held_by": sorted(holders[secret_id])})
        else:
            outcome.deleted.append({**described, "state": SECRET_RELEASED})
            releasable.append(secret_id)
    await drop_secret_entries(db, [entries[secret_id] for secret_id in releasable])
    return outcome


async def drop_secret_entries(db: AsyncSession, entries: list[StoredSecret]) -> None:
    ids = [entry.id for entry in entries]
    if not ids:
        return
    # Children first: PostgreSQL (and SQLite with foreign keys on) enforces both foreign keys.
    await db.execute(delete(SecretRotationLog).where(SecretRotationLog.secret_id.in_(ids)))
    await db.execute(update(SecretAccessAuditLog).where(SecretAccessAuditLog.secret_id.in_(ids)).values(secret_id=None))
    for entry in entries:
        await db.delete(entry)
    await db.flush()
