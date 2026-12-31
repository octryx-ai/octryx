"""Resolve stored references to exact source links visible to the viewer. No passage is inferred."""

from sqlalchemy import and_

from ....models.project.knowledge_evidence import KnowledgeSourceRevisionOrigin as Origin
from .current_reads import Revision, Source, current_revisions


async def resolve_origin_links(db, authorized, urls):
    stmt = (
        current_revisions(authorized.project_id, authorized.principal_keys)
        .join(Origin, and_(Origin.revision_id == Revision.id, Origin.project_id == authorized.project_id))
        .where(Origin.source_url.in_(urls))
        .with_only_columns(
            Origin.source_url, Revision.id, Revision.source_id, Source.display_title, maintain_column_froms=True
        )
    )
    links = {}
    for url, revision_id, source_id, title in await db.execute(stmt):
        if url in links:
            links[url] = None
        else:
            links[url] = {
                "scope": "source_only",
                "source_id": source_id,
                "revision_id": revision_id,
                "source_title": title,
                "source_url": url,
            }
    return {url: link for url, link in links.items() if link is not None}
