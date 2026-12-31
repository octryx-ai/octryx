"""Reading the structured graph for one reader: visibility, nodes and presented citations. A row is visible only when
every revision it cites is visible."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_structured import KnowledgeStructuredNode
from ..access.authorization import AuthorizedWorkspace
from ..ingestion.spans import derive_evidence_key
from ..ledger.citations import ResolvedCitation, resolve_citations
from ..ledger.current_reads import current_revisions
from ..retrieval.locator import citation_link
from ..sources.source_url import line_link

Cite = tuple[str, int, int | None]
CHUNK = 500


def cites_of(raw: object) -> list[Cite]:
    if not isinstance(raw, (list, tuple)):
        return []
    found = []
    for item in raw or ():
        if (isinstance(item, (list, tuple)) and len(item) == 3 and isinstance(item[0], str)
                and type(item[1]) is int and item[1] > 0):
            found.append((item[0], item[1], item[2] if type(item[2]) is int else None))
    return found


async def visible_revisions(db: AsyncSession, authorized: AuthorizedWorkspace, revision_ids: set[str]) -> set[str]:
    visible = current_revisions(authorized.project_id, authorized.principal_keys).subquery()
    wanted = sorted(revision_ids)
    result = set()
    for start in range(0, len(wanted), CHUNK):
        result.update(await db.scalars(select(visible.c.id).where(visible.c.id.in_(wanted[start:start + CHUNK]))))
    return result


def complete_cites(edge, visible: set[str]) -> list[Cite]:
    if edge.revision_id is not None and edge.revision_id not in visible:
        return []
    cites = cites_of(edge.citations)
    if not cites or len(cites) != len(edge.citations) or any(cite[0] not in visible for cite in cites):
        return []
    return cites


async def visible_edges(db: AsyncSession, authorized: AuthorizedWorkspace, edges: list) -> tuple[list, set[str]]:
    revisions = {cite[0] for edge in edges for cite in cites_of(edge.citations)}
    revisions.update(edge.revision_id for edge in edges if edge.revision_id is not None)
    visible = await visible_revisions(db, authorized, revisions)
    return [edge for edge in edges if complete_cites(edge, visible)], visible


@dataclass(slots=True)
class NodeView:
    node_id: str
    node_type: str
    layer: str
    label: str
    properties: dict[str, Any]
    cite: Cite | None
    revisions: set[str] = field(default_factory=set)


async def visible_nodes(
    db: AsyncSession, authorized: AuthorizedWorkspace, node_ids: set[str], *, visible: set[str] | None = None
) -> dict[str, NodeView]:
    rows: list[Any] = []
    wanted = sorted(node_ids)
    for start in range(0, len(wanted), CHUNK):
        result = await db.execute(
            select(KnowledgeStructuredNode)
            .where(
                KnowledgeStructuredNode.project_id == authorized.project_id,
                KnowledgeStructuredNode.node_id.in_(wanted[start : start + CHUNK]),
            )
            .order_by(KnowledgeStructuredNode.node_id, KnowledgeStructuredNode.revision_id)
        )
        rows.extend(result.scalars().all())
    if visible is None:
        visible = await visible_revisions(db, authorized, {row.revision_id for row in rows})
    views: dict[str, NodeView] = {}
    for row in rows:
        if row.revision_id not in visible:
            continue
        view = views.get(row.node_id)
        # A record's own statement wins over a stub made from a mention of it elsewhere.
        if view is None or (view.properties.get("stub") and not (row.properties or {}).get("stub")):
            cite = (row.revision_id, row.span_ordinal, row.line) if row.span_ordinal else None
            revisions = view.revisions if view is not None else set()
            view = views[row.node_id] = NodeView(row.node_id, row.node_type, row.layer, row.label,
                                                 dict(row.properties or {}), cite, revisions)
        view.revisions.add(row.revision_id)
    return views


def present(resolved: ResolvedCitation, line: int | None = None) -> dict[str, Any]:
    if line is not None:
        base = (resolved.source_url or "").split("#", 1)[0] or None
        resolved = dataclasses.replace(resolved, source_url=line_link(base, line, line), line_start=line, line_end=line)
    return {
        "citation": resolved.citation,
        "cite_as": citation_link(resolved),
        "evidence_key": resolved.evidence_key,
        "source_title": resolved.source_title,
        "source_url": resolved.source_url,
        "section": " > ".join(resolved.section_path) or None,
        "page": resolved.page_start,
        "line": line,
        "source_id": resolved.source_id,
        "revision_id": resolved.revision_id,
        **({"repository": resolved.repository} if resolved.repository else {}),
    }


async def presented_citations(
    db: AsyncSession, authorized: AuthorizedWorkspace, cites: list[Cite]
) -> dict[Cite, dict[str, Any]]:
    keys = {cite: derive_evidence_key(cite[0], cite[1]) for cite in cites}
    resolved = await resolve_citations(
        db, authorized.project_id, tuple(sorted(set(keys.values()))), principal_keys=authorized.principal_keys
    )
    return {cite: present(resolved[key], cite[2]) for cite, key in keys.items() if key in resolved}


__all__ = [
    "Cite",
    "NodeView",
    "cites_of",
    "complete_cites",
    "visible_edges",
    "present",
    "presented_citations",
    "visible_nodes",
    "visible_revisions",
]
