"""A handoff's durable lessons become Workspace memory."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItem, WorkItemHandoff
from ...models.project.knowledge_memory import (
    MAX_MEMORY_TEXT_CHARS,
    KnowledgeMemoryItem,
    MemoryAuthorClass,
    MemoryState,
)
from ...time_utils import utc_now
from ..knowledge.access.authorization import AuthorizedWorkspace
from ..knowledge.memory.capture import MemoryProvenance, remember
from ..knowledge.memory.errors import MemoryRefusedError
from ..knowledge.memory.text_guard import content_hash
from ..knowledge.memory.visibility import recallable
from ..knowledge_contracts.workspace import WorkspaceId
from .handoffs import AUTHOR_AGENT, latest_handoff

logger = logging.getLogger(__name__)

SECTION_CLASSES = {"open_decisions": "decision", "pitfalls": "learning", "rules": "convention"}
SECTION_LABELS = {"open_decisions": "open decisions", "pitfalls": "pitfalls", "rules": "rules"}
DONE_STATES = frozenset({"done", "completed"})


def memory_key(work_item_id: str, section: str) -> str:
    return f"handoff:{work_item_id}:{section}"


def _text(item: WorkItem, section: str, value: object) -> str:
    entries = [value] if isinstance(value, str) else [entry for entry in value or [] if isinstance(entry, str)]
    body = "; ".join(entry.strip() for entry in entries if entry.strip())
    if not body:
        return ""
    text = f"{item.source_key} {SECTION_LABELS[section]}: {body}"
    return text if len(text) <= MAX_MEMORY_TEXT_CHARS else text[: MAX_MEMORY_TEXT_CHARS - 1] + "…"


async def _previous(db: AsyncSession, project_id: str, key: str) -> KnowledgeMemoryItem | None:
    statement = (
        select(KnowledgeMemoryItem)
        .where(KnowledgeMemoryItem.project_id == project_id, KnowledgeMemoryItem.turn_ref == key,
               recallable(utc_now()))
        .order_by(KnowledgeMemoryItem.created_at.desc())
        .limit(1)
    )
    return (await db.execute(statement)).scalar_one_or_none()


async def _is_withdrawn(
    db: AsyncSession, *, handoff: WorkItemHandoff, item: WorkItem, section: str, text: str, replaced: bool
) -> bool:
    # A tombstone keeps no text or hash, but it names the handoff it came from, whose section still renders the
    # withdrawn wording. A person may state it again in a later handoff; an agent carrying it over may not.
    states = [MemoryState.FORGOTTEN.value]
    if not replaced:
        # No current item of this section although one was superseded: a person corrected it.
        states += [MemoryState.SUPERSEDED.value, MemoryState.CONTRADICTED.value]
    memory = KnowledgeMemoryItem
    rows = await db.execute(
        select(WorkItemHandoff.sections, memory.state_changed_at)
        .join(memory, memory.session_id == WorkItemHandoff.id)
        .where(
            memory.project_id == handoff.project_id,
            WorkItemHandoff.project_id == handoff.project_id,
            memory.turn_ref == memory_key(handoff.work_item_id, section),
            memory.state.in_(states),
        )
    )
    digest = content_hash(text)
    return any(
        content_hash(_text(item, section, dict(sections or {}).get(section))) == digest
        and (handoff.author_kind == AUTHOR_AGENT or changed_at is None or handoff.created_at <= changed_at)
        for sections, changed_at in rows.all()
    )


async def capture_handoff_memory(db: AsyncSession, handoff: WorkItemHandoff) -> list[str]:
    item = await db.get(WorkItem, handoff.work_item_id)
    try:
        workspace = WorkspaceId.parse(handoff.project_id)
    except Exception:  # noqa: BLE001 - a Workspace the knowledge layer cannot address has no memory
        logger.info("Handoff memory skipped: Workspace id is not addressable")
        return []
    authorized = AuthorizedWorkspace(workspace=workspace, project_id=handoff.project_id, role="admin")
    author_class = (MemoryAuthorClass.MODEL_INFERRED if handoff.author_kind == AUTHOR_AGENT
                    else MemoryAuthorClass.HUMAN_STATED)
    outcomes: list[str] = []
    sections = dict(handoff.sections or {})
    for section, item_class in SECTION_CLASSES.items():
        text = _text(item, section, sections.get(section)) if item is not None else ""
        if not text:
            continue
        key = memory_key(handoff.work_item_id, section)
        previous = await _previous(db, handoff.project_id, key)
        if (previous is None or previous.content_hash != content_hash(text)) and await _is_withdrawn(
            db, handoff=handoff, item=item, section=section, text=text, replaced=previous is not None
        ):
            outcomes.append("withdrawn")
            continue
        try:
            result = await remember(
                db, authorized=authorized,
                provenance=MemoryProvenance(user_id=handoff.author_user_id, session_id=handoff.id, turn_ref=key),
                text=text, scope="workspace", item_class=item_class, author_class=author_class,
            )
        except MemoryRefusedError as error:
            logger.info("Handoff memory refused for one section: %s", error.reason)
            outcomes.append("refused")
            continue
        if previous is not None and result.item.id != previous.id and result.outcome == "recorded":
            result.item.supersedes_id = previous.id
            previous.state = MemoryState.SUPERSEDED.value
            previous.state_changed_by = handoff.author_user_id
            previous.state_changed_at = utc_now()
        outcomes.append(result.outcome)
    await db.flush()
    return outcomes


async def capture_latest_handoff_memory(db: AsyncSession, work_item_id: str) -> list[str]:
    handoff = await latest_handoff(db, work_item_id)
    return await capture_handoff_memory(db, handoff) if handoff is not None else []


async def capture_if_done(db: AsyncSession, work_item_id: str) -> list[str]:
    item = await db.get(WorkItem, work_item_id)
    if item is None:
        return []
    await db.refresh(item)
    if str(item.work_state or "").lower() not in DONE_STATES:
        return []
    return await capture_latest_handoff_memory(db, work_item_id)


__all__ = [
    "DONE_STATES",
    "SECTION_CLASSES",
    "capture_handoff_memory",
    "capture_if_done",
    "capture_latest_handoff_memory",
    "memory_key",
]
