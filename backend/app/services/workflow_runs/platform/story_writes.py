"""What a run's context says about the stories of its epic: created, maybe created, or never sent."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ....models.runtime.secure_work import WorkItem
from ..write_compat import STORY_SLOT
from .external_writes import DELIVERED, UNRESOLVED, writes

OUTPUT_KIND = "story_plan"
PROGRESS_KEY = "story_split"


def story_slot(epic_key: str, title: str) -> str:
    digest = hashlib.sha256(f"{epic_key}\n{title}".encode()).hexdigest()[:16]
    return f"{STORY_SLOT}{digest}"


def _story_writes(run: WorkflowRun) -> dict[str, dict[str, Any]]:
    return {slot: intent for slot, intent in writes(run).items() if slot.startswith(STORY_SLOT)}


def open_stories(run: WorkflowRun) -> dict[str, dict[str, Any]]:
    # The tracker may hold a story of this run that its progress does not name yet, and the sync may have imported it.
    return {slot: intent for slot, intent in _story_writes(run).items()
            if intent.get("state") in {DELIVERED, *UNRESOLVED}}


def created_stories(run: WorkflowRun) -> dict[str, str]:
    progress = dict(dict(run.context or {}).get(PROGRESS_KEY) or {})
    return {str(title): str(key) for title, key in dict(progress.get("created") or {}).items()}


def planned_stories(run: WorkflowRun) -> list[dict[str, Any]]:
    from ..phase_outputs import recorded_output

    envelope = recorded_output(run, OUTPUT_KIND) or {}
    return list(dict(envelope.get("record") or {}).get("stories") or [])


def split_started(run: WorkflowRun) -> bool:
    # The progress is stored, even empty, once the earlier runs' stories are settled.
    return PROGRESS_KEY in dict(run.context or {}) or bool(_story_writes(run))


def _split_finished(run: WorkflowRun) -> bool:
    from ..epic_chain import STORIES_KEY

    return isinstance(dict(run.context or {}).get(STORIES_KEY), list)


async def epic_children(db: AsyncSession, epic: WorkItem) -> list[WorkItem]:
    return list((await db.execute(
        select(WorkItem).where(WorkItem.epic_key == epic.source_key, WorkItem.project_id == epic.project_id)
        .order_by(WorkItem.created_at, WorkItem.source_key))).scalars().all())


async def interrupted_splits(db: AsyncSession, run: WorkflowRun, children: list[WorkItem]) -> list[WorkflowRun]:
    from ..succession import earlier_runs

    splits: list[WorkflowRun] = []
    for earlier in await earlier_runs(db, run, same_repository=False):
        if children and _split_finished(earlier):
            break  # that run finished the split: what came before it is settled
        splits.append(earlier)
    # A story that was refused, held or confirmed absent leaves a split as unfinished as an unproven one.
    unfinished = any(open_stories(earlier) or (split_started(earlier) and not _split_finished(earlier))
                     for earlier in splits)
    return splits if unfinished else []


async def awaited_stories(db: AsyncSession, run: WorkflowRun) -> list[tuple[WorkflowRun, str, dict[str, Any]]]:
    # The unproven stories of earlier runs that this run's own split waits for.
    if not run.work_item_id or split_started(run) or _split_finished(run) or not planned_stories(run):
        return []
    epic = await db.get(WorkItem, run.work_item_id)
    splits = await interrupted_splits(db, run, await epic_children(db, epic))
    return [(earlier, slot, intent) for earlier in splits for slot, intent in _story_writes(earlier).items()
            if intent.get("state") in UNRESOLVED]


async def story_key_taken(db: AsyncSession, run: WorkflowRun, slot: str, key: str) -> bool:
    epic = await db.get(WorkItem, run.work_item_id)
    receipts = {dict(intent.get("receipt") or {}).get("ticket_id")
                for other, intent in _story_writes(run).items() if other != slot}
    return key in {epic.source_key, *created_stories(run).values(), *receipts}


__all__ = ["OUTPUT_KIND", "PROGRESS_KEY", "STORY_SLOT", "awaited_stories", "created_stories", "epic_children",
           "interrupted_splits", "open_stories", "planned_stories", "split_started", "story_key_taken", "story_slot"]
