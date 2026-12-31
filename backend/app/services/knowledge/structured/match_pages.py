"""One reader's page of the structured nodes whose name contains the search term."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_structured import KnowledgeStructuredNode
from ..access.authorization import AuthorizedWorkspace
from ..ledger.current_reads import current_revisions

MAX_MATCHES = 50


@dataclass(frozen=True, slots=True)
class MatchPage:
    node_ids: tuple[str, ...]
    total: int
    page: int
    size: int

    @property
    def has_next(self) -> bool:
        return max(1, self.page) * self.size < self.total

    def stats(self) -> dict[str, Any]:
        return {"total": self.total, "page": self.page, "page_size": self.size, "has_next": self.has_next}


async def match_page(
    db: AsyncSession, authorized: AuthorizedWorkspace, *, profile_id: str, layers: tuple[str, ...], query: str,
    max_nodes: int, page: int,
) -> MatchPage:
    node = KnowledgeStructuredNode
    # The permission check is part of the count, so a total never reveals a restricted source.
    matching = (
        select(node.node_id)
        .where(node.project_id == authorized.project_id, node.profile == profile_id, node.layer.in_(layers),
               node.revision_id.in_(current_revisions(authorized.project_id, authorized.principal_keys)),
               func.lower(node.label).contains(query, autoescape=True))
        .distinct()
    ).subquery()
    # Half the window stays free for the neighbours that explain the matches.
    size = min(MAX_MATCHES, max(1, max_nodes // 2))
    # The label scan is the expensive part, so one read answers both the page and the total.
    window = select(matching.c.node_id, func.count().over().label("total")).order_by(matching.c.node_id).limit(size)
    rows = (await db.execute(window.offset((max(1, page) - 1) * size))).all()
    if not rows and page > 1:
        # Past the end: the total is unknown from an empty page, and the last page is served instead.
        total = int(await db.scalar(select(func.count()).select_from(matching)) or 0)
        page = min(page, max(1, (total + size - 1) // size))
        rows = (await db.execute(window.offset((page - 1) * size))).all() if total else []
    total = int(rows[0].total) if rows else 0
    return MatchPage(tuple(str(row.node_id) for row in rows), total, page, size)


__all__ = ["MAX_MATCHES", "MatchPage", "match_page"]
