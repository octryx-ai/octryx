"""The composition rows a Workspace gets on its first load, also when several requests load it at the same time."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import literal, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.core import ensure_savepoint_transaction
from ...models import ControlPlaneRuntimeTarget, WorkspaceCapabilityBinding
from .service import seed_workspace_bundle_foundation, sync_workspace_runtime_catalog_bindings

_ATTEMPTS = 3


async def _write_missing(db: AsyncSession, write: Callable[[], Awaitable[Any]]) -> None:
    # ``write`` adds only what it does not find, so after another request's commit its next attempt finds those rows.
    # A conflict that stays is no parallel request and is raised. The caller's own pending changes are flushed first:
    # they are outside the savepoint, and an error in them is never taken for a conflict here.
    await db.flush()
    await ensure_savepoint_transaction(db)
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            async with db.begin_nested():
                await write()
                await db.flush()
            return
        except IntegrityError:
            if attempt == _ATTEMPTS:
                raise


async def ensure_workspace_foundation(db: AsyncSession, *, workspace_id: str) -> None:
    await _write_missing(db, lambda: seed_workspace_bundle_foundation(db, workspace_id=workspace_id))


async def ensure_runtime_bindings(db: AsyncSession, *, workspace_id: str) -> bool:
    # A previously loaded Workspace needs refreshing if bindings were missing.
    bound = select(WorkspaceCapabilityBinding.binding_key).where(
        WorkspaceCapabilityBinding.workspace_id == workspace_id)
    missing = (await db.execute(select(ControlPlaneRuntimeTarget.id).where(
        ControlPlaneRuntimeTarget.is_active.is_(True),
        literal("runtime-target:").concat(ControlPlaneRuntimeTarget.id).not_in(bound)).limit(1))).first()
    if missing is None:
        # Nothing to insert: only the capability types follow a changed runtime target, without SQLite's write lock.
        return bool(await sync_workspace_runtime_catalog_bindings(db, workspace_id=workspace_id))
    await _write_missing(db, lambda: sync_workspace_runtime_catalog_bindings(db, workspace_id=workspace_id))
    return True


__all__ = ["ensure_runtime_bindings", "ensure_workspace_foundation"]
