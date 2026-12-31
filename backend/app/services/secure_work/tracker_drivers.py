"""Runs a transition's write-back through the item's source adapter (``source_write_back``)."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItem
from ...models.runtime.secure_work import WorkItemWorkflowDefinition
from ...models.runtime.work_persistence_compat import PREVIEW_KEY
from .external_actions import run_tracker_action
from .platform_items import PLATFORM_SOURCE_TYPE
from .source_write_back import adapter_preview, will_write_source, write_back_of
from .sync_policy import SYNC_MODE_EXECUTE, effective_sync_mode, load_item_intake

logger = logging.getLogger(__name__)

STATUS_NO_DRIVER = "no_driver"
STATUS_PROPOSED = "proposed"


def _no_driver(source_type: str, item: WorkItem) -> dict[str, Any]:
    logger.warning("tracker_state_sync.no_driver source_type=%s work_item=%s", source_type, item.source_key)
    return {"status": STATUS_NO_DRIVER, "source_type": source_type}


async def execute_tracker_state_sync(
    db: AsyncSession,
    *,
    item: WorkItem,
    workflow: WorkItemWorkflowDefinition,
    preview: dict[str, Any],
) -> dict[str, Any] | None:
    source_type = str(item.source_type or "").strip().lower()
    if source_type == PLATFORM_SOURCE_TYPE:
        return None
    await load_item_intake(db, item)
    adapter = write_back_of(source_type)
    if adapter is None:
        # The configured mode, not activation: nothing is called, and the gap must stay visible in the preview.
        mode = effective_sync_mode(getattr(workflow, "sync_policy_json", None), item)
        return _no_driver(source_type, item) if mode == SYNC_MODE_EXECUTE else None
    sync = preview.get(PREVIEW_KEY) or {}
    if not will_write_source(item, workflow, sync):
        return None
    actor = preview.get("applied_by") or {}
    if not actor.get("person") and not getattr(adapter, "unattended_write_back", False):
        return {"executed": False, "status": STATUS_PROPOSED, "reason": "awaits_person",
                "target_status": sync.get("target_status")}
    driver, given = adapter.state_sync_driver, adapter_preview(preview)
    if actor.get("user_id"):
        return await run_tracker_action(db, driver=driver, item=item, workflow=workflow, preview=given)
    return {"executed": False, "status": STATUS_PROPOSED, "reason": "missing_actor"}


__all__ = ["STATUS_NO_DRIVER", "STATUS_PROPOSED", "execute_tracker_state_sync"]
