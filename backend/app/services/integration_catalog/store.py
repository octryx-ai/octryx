"""Workspace catalog entries. Writers match both ID and revision because removal resets the counter.
The caller owns the transaction."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ...models.integration.catalog import WorkspaceIntegrationEntry
from ...time_utils import utc_now

FIRST_REVISION = 1
_KEY = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:\.[a-z0-9]+(?:-[a-z0-9]+)*)+")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_COLUMNS = WorkspaceIntegrationEntry.__table__.c


class RevisionConflict(Exception):  # noqa: N818 - the name is the store's public contract
    def __init__(self, key: str) -> None:
        super().__init__(f"{key} was changed or removed since it was read; read it again before changing it")


def _require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def _text(value: Any, limit: int) -> bool:
    return isinstance(value, str) and 0 < len(value) <= limit


def _check_target(key: Any, expected_revision: Any) -> None:
    _require(_text(key, _COLUMNS.integration_key.type.length) and _KEY.fullmatch(key) is not None,
             "the integration key is a dotted plugin id")
    _require(type(expected_revision) is int and expected_revision >= 0,
             "expected_revision is 0 for a new entry, else the revision that was read")


# What the columns can hold; whether the values fit the manifest is the caller's check. No message repeats a value.
def _check_values(*, enabled: Any, manifest_digest: Any, version: Any, settings: Any, permissions: Any,
                  actor_id: Any) -> None:
    _require(isinstance(enabled, bool), "enabled is true or false")
    _require(isinstance(manifest_digest, str) and _DIGEST.fullmatch(manifest_digest) is not None,
             "manifest_digest is a lowercase sha256 hex digest")
    _require(_text(version, _COLUMNS.version.type.length), "version is a short text")
    _require(isinstance(settings, dict) and all(isinstance(name, str) and isinstance(value, str | int)
                                                for name, value in settings.items()),
             "settings map names to texts, integers or booleans")
    _require(isinstance(permissions, list) and all(isinstance(name, str) and name for name in permissions),
             "permissions is a list of names")
    _require(len(set(permissions)) == len(permissions), "permissions names each permission once")
    _require(_text(actor_id, _COLUMNS.updated_by.type.length), "actor_id names the user who makes the change")


# A new entry has no id yet; every other change names the one it read.
def _check_identity(key: str, expected_revision: int, expected_id: Any) -> None:
    if not (isinstance(expected_id, str) if expected_revision else expected_id is None):
        raise RevisionConflict(key)


def _is(workspace_id: str, key: str) -> tuple[Any, Any]:
    return (WorkspaceIntegrationEntry.workspace_id == workspace_id, WorkspaceIntegrationEntry.integration_key == key)


def _as_read(workspace_id: str, key: str, expected_revision: int, expected_id: str | None) -> tuple[Any, ...]:
    return (*_is(workspace_id, key), WorkspaceIntegrationEntry.id == expected_id,
            WorkspaceIntegrationEntry.revision == expected_revision)


async def entries(db: AsyncSession, workspace_id: str) -> list[WorkspaceIntegrationEntry]:
    return list((await db.execute(
        select(WorkspaceIntegrationEntry).where(WorkspaceIntegrationEntry.workspace_id == workspace_id)
        .order_by(WorkspaceIntegrationEntry.integration_key))).scalars())


async def _write(db: AsyncSession, workspace_id: str, key: str, expected_revision: int, expected_id: str | None,
                 values: dict[str, Any]) -> int:
    if expected_revision:
        changed = await db.execute(
            update(WorkspaceIntegrationEntry)
            .where(*_as_read(workspace_id, key, expected_revision, expected_id))
            .values(**values, revision=expected_revision + 1).execution_options(synchronize_session=False))
        return changed.rowcount
    # Of two simultaneous first writes the later one waits for the earlier, then inserts nothing.
    insert = postgresql_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    created = await db.execute(
        insert(WorkspaceIntegrationEntry.__table__)
        .values(workspace_id=workspace_id, integration_key=key, revision=FIRST_REVISION, **values)
        .on_conflict_do_nothing(index_elements=["workspace_id", "integration_key"]))
    return created.rowcount


async def save(db: AsyncSession, workspace_id: str, key: str, *, enabled: bool, manifest_digest: str, version: str,
               settings: dict[str, Any], permissions: list[str], expected_revision: int, actor_id: str,
               capabilities: list[str], expected_id: str | None = None) -> WorkspaceIntegrationEntry:
    _check_target(key, expected_revision)
    _check_values(enabled=enabled, manifest_digest=manifest_digest, version=version, settings=settings,
                  permissions=permissions, actor_id=actor_id)
    _check_identity(key, expected_revision, expected_id)
    _require(isinstance(capabilities, list) and all(_text(name, 80) for name in capabilities)
             and len(set(capabilities)) == len(capabilities) and (not enabled or bool(capabilities)),
             "an enabled integration requires its declared capabilities")
    written = await _write(db, workspace_id, key, expected_revision, expected_id, {
        "enabled": enabled, "manifest_digest": manifest_digest, "version": version, "settings_json": dict(settings),
        "capabilities_json": list(capabilities), "permissions_json": list(permissions),
        "updated_at": utc_now(), "updated_by": actor_id})
    if written != 1:
        raise RevisionConflict(key)
    return (await db.execute(select(WorkspaceIntegrationEntry).where(*_is(workspace_id, key))
                             .execution_options(populate_existing=True))).scalar_one()


async def remove(db: AsyncSession, workspace_id: str, key: str, *, expected_revision: int,
                 expected_id: str | None = None) -> None:
    _check_target(key, expected_revision)
    _check_identity(key, expected_revision, expected_id)
    removed = await db.execute(delete(WorkspaceIntegrationEntry).where(
        *_as_read(workspace_id, key, expected_revision, expected_id)))
    if removed.rowcount != 1:
        raise RevisionConflict(key)


__all__ = ["RevisionConflict", "entries", "remove", "save"]
