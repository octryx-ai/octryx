"""Claims (versioned facts) attached to graph nodes."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete as sa_delete
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import KnowledgeClaim, KnowledgeGraphNode
from ..row_access import RowFilter, claim_filter


async def add_claim(
    db: AsyncSession,
    *,
    project_id: str | None,
    subject_node_id: str,
    statement: str,
    claim_type: str = "fact",
    object_node_id: str | None = None,
    valid_from_label: str | None = None,
    valid_until_label: str | None = None,
    source_refs: list[str] | None = None,
) -> KnowledgeClaim:
    claim = KnowledgeClaim(
        id=str(uuid.uuid4()),
        project_id=project_id,
        subject_node_id=subject_node_id,
        object_node_id=object_node_id,
        claim_type=claim_type,
        statement=statement,
        valid_from_label=valid_from_label,
        valid_until_label=valid_until_label,
        source_refs=list(source_refs or []),
    )
    db.add(claim)
    await db.flush()
    return claim


async def replace_claims_of_type(
    db: AsyncSession,
    *,
    project_id: str | None,
    subject_node_id: str,
    claim_type: str,
    claims: list[dict[str, Any]],
) -> int:
    """Replace all claims of one type on a node with a fresh set."""
    existing_ids = (
        (
            await db.execute(
                select(KnowledgeClaim.id).where(
                    KnowledgeClaim.subject_node_id == subject_node_id,
                    KnowledgeClaim.claim_type == claim_type,
                )
            )
        )
        .scalars()
        .all()
    )
    if existing_ids:
        await db.execute(sa_delete(KnowledgeClaim).where(KnowledgeClaim.id.in_(existing_ids)))
    created = 0
    for claim in claims:
        statement = str(claim.get("statement") or "").strip()
        if not statement:
            continue
        await add_claim(
            db,
            project_id=project_id,
            subject_node_id=subject_node_id,
            statement=statement,
            claim_type=claim_type,
            valid_from_label=claim.get("valid_from_label"),
            source_refs=list(claim.get("source_refs") or []),
        )
        created += 1
    return created


async def get_claims_for_node(
    db: AsyncSession, *, node_id: str, visible: RowFilter | None = None
) -> list[KnowledgeClaim]:
    active = select(KnowledgeGraphNode.id).where(KnowledgeGraphNode.status == "active")
    stmt = (
        select(KnowledgeClaim)
        .where(
            KnowledgeClaim.subject_node_id == node_id,
            KnowledgeClaim.status == "active",
            KnowledgeClaim.subject_node_id.in_(active),
            or_(KnowledgeClaim.object_node_id.is_(None), KnowledgeClaim.object_node_id.in_(active)),
        )
        .order_by(KnowledgeClaim.created_at, KnowledgeClaim.id)
    )
    claims = list((await db.execute(stmt)).scalars().all())
    readable = claim_filter(db, visible)
    return await readable(claims) if readable else claims
