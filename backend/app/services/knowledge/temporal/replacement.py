"""Invalidate the extraction of a partial parse without losing independent support for a fact."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    OUTBOX_OPERATION_EXTRACT_GRAPH,
    OUTBOX_STATE_CLAIMED,
    OUTBOX_STATE_PENDING,
    KnowledgeProjectionOutboxEntry,
)
from ....models.project.knowledge_temporal import KnowledgeGraphEpisode
from .postgres_extraction import detach_edge_episodes


async def extraction_idle(db: AsyncSession, project_id: str, revision_id: str) -> bool:
    entry = KnowledgeProjectionOutboxEntry
    state = await db.scalar(select(entry.state).where(
        entry.project_id == project_id, entry.revision_id == revision_id,
        entry.operation == OUTBOX_OPERATION_EXTRACT_GRAPH,
    ).with_for_update())
    return state not in (OUTBOX_STATE_CLAIMED, OUTBOX_STATE_PENDING)


async def detach_episodes(db: AsyncSession, project_id: str, revision_id: str) -> None:
    episode = KnowledgeGraphEpisode
    removed = await db.scalars(delete(episode).where(
        episode.project_id == project_id, episode.revision_id == revision_id,
    ).returning(episode.episode_uuid))
    ids = list(removed)
    if not ids or db.get_bind().dialect.name != "postgresql":
        return
    await detach_edge_episodes(db, project_id, ids)
