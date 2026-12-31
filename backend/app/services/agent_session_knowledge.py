"""One ingested agent session becomes knowledge: its text chunks, its graph record and the entities of its text. Every
step is best effort, so a failed one never loses the session."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User
from .error_facts import error_text
from .knowledge_chunking import index_source_chunks
from .knowledge_graph.agent_sessions import (
    AgentSessionRecord,
    extract_agent_session_entities,
    ingest_agent_session_record,
)

logger = logging.getLogger(__name__)


def _session_text(record: AgentSessionRecord) -> str:
    parts = [record.summary, record.content]
    return "\n\n".join(part for part in parts if part.strip()).strip()


async def _index_chunks(
    db: AsyncSession, *, project_id: str, record: AgentSessionRecord, text: str, result: dict[str, Any]
) -> None:
    try:
        chunks = await index_source_chunks(
            db,
            project_id=project_id,
            source_ref=record.source_ref,
            text=text,
            source_kind="agent_session",
            tags=list(record.tags),
        )
        result["chunks_indexed"] = int(chunks.get("created") or 0) + int(chunks.get("updated") or 0)
        if chunks.get("embed_error"):
            result["errors"].append(f"chunk embed: {chunks['embed_error']}")
    except Exception as exc:  # noqa: BLE001 - chunking must not sink the ingest
        result["errors"].append(f"chunks: {error_text('agent_session_chunking_failed', exc)}")
        logger.exception("agent_session_graph.chunk_failed", extra={"session_id": record.session_id})


async def process_agent_session_knowledge(
    db: AsyncSession,
    *,
    project_id: str,
    record: AgentSessionRecord,
    user: User,
    workspace_ref: str = "",
    models: list[str] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "chunks_indexed": 0,
        "graph_entities": 0,
        "graph_relations": 0,
        "extraction": "skipped",
        "errors": [],
    }
    text = _session_text(record)
    if not text:
        return result

    await _index_chunks(db, project_id=project_id, record=record, text=text, result=result)

    try:
        await ingest_agent_session_record(
            db,
            project_id=project_id,
            record=record,
            user=user,
            workspace_ref=workspace_ref,
            models=models,
        )
        result["graph_entities"] += 1
    except Exception as exc:  # noqa: BLE001
        result["errors"].append(f"record: {error_text('agent_session_record_failed', exc)}")
        logger.exception("agent_session_graph.record_failed", extra={"session_id": record.session_id})

    await extract_agent_session_entities(db, project_id=project_id, record=record, text=text, result=result)
    return result


__all__ = ["process_agent_session_knowledge"]
