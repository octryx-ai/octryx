"""Source-neutral names of a workflow's write-back settings."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.exc import NoInspectionAvailable
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.orm.util import identity_key

from ...models import WorkItem, WorkItemSyncConfig, WorkItemWorkflowDefinition
from .activation import CODE_WRITE_DISABLED, WorkActivationError, binding_problem, require_active_binding

DEFAULT_MOVE = "default_status_category"
SYNC_MODE_EXECUTE = "execute"
SYNC_MODE_DRY_RUN = "dry_run_only"
SYNC_MODES = (SYNC_MODE_DRY_RUN, SYNC_MODE_EXECUTE)
SOURCE_SYNC_MODE_KEY = "sync_mode"
STATUS_KEY = "source_status"
TRANSITION_KEY = "source_transition"


def _value(entry: Any, key: str) -> Any:
    value = entry.get(key) if isinstance(entry, Mapping) else None
    return None if value in (None, "") else value


def sync_mode(policy: Any) -> str:
    return str(_value(policy, SOURCE_SYNC_MODE_KEY) or "").strip()


def intake_sync_mode(options: Any) -> str:
    # The save API only stores ``SYNC_MODES``, so an unknown stored value is no mode and the workflow default applies.
    mode = str(options.get(SOURCE_SYNC_MODE_KEY) or "").strip() if isinstance(options, Mapping) else ""
    return mode if mode in SYNC_MODES else ""


def _loaded_intake(item: Any) -> Any:
    # The gates are synchronous, so the row must already be in the session: ``load_item_intake`` attaches it at every
    # async entry point.
    config_id = getattr(item, "sync_config_id", None)
    if not config_id:
        return None
    try:
        state = inspect(item)
    except NoInspectionAvailable:
        return getattr(item, "sync_config", None)
    if "sync_config" in state.dict:
        return state.dict["sync_config"]
    if state.session is None:
        return None
    return state.session.identity_map.get(identity_key(WorkItemSyncConfig, config_id))


async def load_item_intake(db: AsyncSession, item: Any) -> None:
    # The synchronous gates must see the intake's stored ``is_active`` and ``sync_mode``, not an earlier read.
    config_id = getattr(item, "sync_config_id", None)
    if config_id and isinstance(db, AsyncSession) and isinstance(item, WorkItem):
        intake = await db.get(WorkItemSyncConfig, config_id, populate_existing=True)
        if intake is not None:
            # Held on the item: the session's identity map is weak and would drop an unreferenced row again.
            set_committed_value(item, "sync_config", intake)


def item_sync_mode(item: Any) -> str:
    intake = _loaded_intake(item)
    return intake_sync_mode(getattr(intake, "sync_options_json", None)) if intake is not None else ""


def effective_sync_mode(policy: Any, item: Any = None, *, source_mode: str = "") -> str:
    return source_mode or (item_sync_mode(item) if item is not None else "") or sync_mode(policy)


def executes(policy: Any, item: Any = None, *, source_mode: str = "") -> bool:
    if item is not None and binding_problem(item, _loaded_intake(item)) is not None:
        return False
    return effective_sync_mode(policy, item, source_mode=source_mode) == SYNC_MODE_EXECUTE


async def require_write_back(db: AsyncSession, item_id: str, workflow_id: str | None) -> None:
    # The last gate before a write reads stored state only; the caller's objects may be stale.
    options = await require_active_binding(db, item_id)
    policy = None
    if workflow_id != DEFAULT_MOVE:
        workspace = select(WorkItem.project_id).where(WorkItem.id == item_id).scalar_subquery()
        flow = WorkItemWorkflowDefinition
        row = (await db.execute(select(flow.sync_policy_json).where(
            flow.id == workflow_id, flow.is_active.is_(True),
            flow.project_id.is_(None) | (flow.project_id == workspace)))).one_or_none()
        if row is None:
            raise WorkActivationError(CODE_WRITE_DISABLED)
        policy = row.sync_policy_json
    if not executes(policy, source_mode=intake_sync_mode(options)):
        raise WorkActivationError(CODE_WRITE_DISABLED)


def mapped_status(entry: Any) -> Any:
    return _value(entry, STATUS_KEY)


def mapped_transition(entry: Any) -> Any:
    return _value(entry, TRANSITION_KEY)


__all__ = [
    "DEFAULT_MOVE",
    "SOURCE_SYNC_MODE_KEY",
    "STATUS_KEY",
    "SYNC_MODES",
    "SYNC_MODE_DRY_RUN",
    "SYNC_MODE_EXECUTE",
    "TRANSITION_KEY",
    "effective_sync_mode",
    "executes",
    "intake_sync_mode",
    "item_sync_mode",
    "load_item_intake",
    "mapped_status",
    "mapped_transition",
    "require_write_back",
    "sync_mode",
]
