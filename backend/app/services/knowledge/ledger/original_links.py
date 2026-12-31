"""Links to recorded originals for citations, from authorized metadata only."""
# Listing never touches the object store. The original route rechecks access and content when a link is opened.

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    REVISION_STATE_TOMBSTONED,
    KnowledgeEvidenceSource,
    KnowledgeSourceRevision,
)
from ...answer_evidence.knowledge_original_links import knowledge_original_path
from ..access.authorization import AuthorizedWorkspace
from ..access.source_acl import visible_source
from .citations import ResolvedCitation


async def recorded_original_links(
    db: AsyncSession,
    *,
    authorized: AuthorizedWorkspace,
    facts_workspace_id: str,
    citations: Iterable[ResolvedCitation],
) -> dict[str, str]:
    # Original route path by revision id. A revision that is absent here has no recorded original for this reader.
    project_id = authorized.project_id
    # The route authorizes the reader's own Workspace; a bound library's original would not open there.
    if facts_workspace_id != project_id:
        return {}
    wanted = {item.revision_id: item.source_id for item in citations}
    if not wanted:
        return {}
    # The same access predicates as the original route's own lookup (``original._locate``).
    rows = await db.execute(
        select(KnowledgeSourceRevision.id, KnowledgeSourceRevision.source_id)
        .join(KnowledgeEvidenceSource, KnowledgeEvidenceSource.id == KnowledgeSourceRevision.source_id)
        .where(
            KnowledgeSourceRevision.project_id == project_id,
            KnowledgeEvidenceSource.project_id == project_id,
            KnowledgeSourceRevision.id.in_(list(wanted)),
            KnowledgeSourceRevision.state != REVISION_STATE_TOMBSTONED,
            func.trim(KnowledgeSourceRevision.object_bucket) != "",
            func.trim(KnowledgeSourceRevision.object_key) != "",
            visible_source(project_id, KnowledgeEvidenceSource.source_key, authorized.principal_keys),
        )
    )
    links: dict[str, str] = {}
    for revision_id, source_id in rows:
        path = knowledge_original_path(project_id, source_id, revision_id)
        if path is not None and wanted[revision_id] == source_id:
            links[revision_id] = path
    return links


__all__ = ["recorded_original_links"]
