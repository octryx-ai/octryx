"""Apply host policy to adapter write-back and translate stored previews."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItem
from ...models.runtime.work_persistence_compat import PREVIEW_KEY, WRITES_KEY
from .intake import registry
from .intake.protocol import WRITE_BACK_MEMBERS
from .sync_policy import executes
from .work_item_details import source_sync_preview

WRITES = "will_mutate_source"


def write_back_of(source_type: object) -> Any | None:
    source = registry.source_for(source_type)
    return source if all(callable(getattr(source, name, None)) for name in WRITE_BACK_MEMBERS) else None


def adapter_preview(preview: dict[str, Any]) -> dict[str, Any]:
    return {**preview, "source_sync_preview": source_sync_preview(preview.get(PREVIEW_KEY))}


def will_write_source(item: WorkItem, workflow: Any, sync_preview: dict[str, Any]) -> bool:
    # The host's double opt-in comes first; an adapter only narrows it.
    adapter = write_back_of(item.source_type)
    if adapter is None or not sync_preview.get("sync_back"):
        return False
    if not executes(getattr(workflow, "sync_policy_json", None), item):
        return False
    return bool(adapter.will_write(item, workflow, sync_preview))


async def check_transition(db: AsyncSession, *, item: WorkItem, preview: dict[str, Any]) -> None:
    sync = preview[PREVIEW_KEY]
    for key, value in (("target_status_resolved", bool(sync.get("target_status"))), ("transition_available", None),
                       ("offered_transitions", [])):
        sync.setdefault(key, value)
    check = getattr(write_back_of(item.source_type), "check_transition", None)
    if check is None or not sync.get(WRITES_KEY):
        return
    learned = dict(await check(db, item=item, preview=adapter_preview(preview)) or {})
    allowed = bool(learned.pop(WRITES, True)) and bool(learned.pop(WRITES_KEY, True))
    sync.update(learned)
    sync[WRITES_KEY] = bool(sync[WRITES_KEY]) and allowed  # a check blocks a write, it never enables one


def write_effects(item: WorkItem, preview: dict[str, Any]) -> list[dict[str, Any]]:
    adapter = write_back_of(item.source_type)
    if adapter is None or not preview[PREVIEW_KEY].get(WRITES_KEY):
        return []
    return list(adapter.write_effects(item, adapter_preview(preview)) or [])


def source_label(source_type: object) -> str:
    entry = registry.entry_of(source_type)
    return entry.label if entry is not None else "The source"


__all__ = ["adapter_preview", "check_transition", "source_label", "will_write_source",
           "write_back_of", "write_effects"]
