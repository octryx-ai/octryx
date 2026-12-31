"""Read the source families and a bounded page from the same set of current evidence."""

from sqlalchemy import and_, case, func, select

from ....models.project.knowledge_evidence import KnowledgeEvidenceSource as Source
from ....models.project.knowledge_evidence import KnowledgeSourceRevision as Revision
from ....models.project.knowledge_source_sync import KnowledgeSourceConnector as Connector
from ....models.project.knowledge_source_sync import KnowledgeSourceSyncItem as Item
from ..ledger.current_reads import current_revisions, first_mentions

PAGE_SIZE = 6


def source_families(auth, query=""):
    project = auth.project_id
    # The current-revision reader already joined the source and enforced the ACL.
    statement = first_mentions(auth, query) if query else (
        current_revisions(project, auth.principal_keys).group_by(Revision.id)
    )
    return (
        statement.add_columns(
            Revision.media_type,
            Source.display_title,
            func.coalesce(func.min(Connector.kind), "document").label("family"),
        )
        .outerjoin(Item, and_(Item.source_id == Source.id, Item.project_id == project))
        .outerjoin(Connector, and_(Connector.id == Item.connector_id, Connector.project_id == project))
        .group_by(Revision.media_type, Source.display_title)
    )


async def source_page(db, auth, query, family, title, page):
    hits = source_families(auth, query).subquery()
    group = hits.c.family
    order = [hits.c.display_title, hits.c.revision_id]
    statement = select(
        group, hits.c.revision_id, hits.c.ordinal,
        func.count().over(partition_by=group).label("count"),
    )
    if title:
        accepted = func.lower(hits.c.display_title).contains(title.lower(), autoescape=True)
        order.insert(0, case((accepted, 0), else_=1))
        statement = statement.add_columns(
            func.sum(case((accepted, 1), else_=0)).over(partition_by=group).label("filtered")
        )
    ranked = statement.add_columns(
        func.row_number().over(partition_by=group, order_by=order).label("rank"),
    ).subquery()
    # Each family returns at least its count, even if the title filter removes all its matches.
    total = ranked.c.filtered if title else ranked.c.count
    start = (max(1, page) - 1) * PAGE_SIZE
    last = total - 1 - (total - 1) % PAGE_SIZE
    offset = case((total == 0, 0), (total <= start, last), else_=start)
    rows = (await db.execute(
        select(ranked, total.label("total"))
        .where(ranked.c.rank.between(offset + 1, offset + PAGE_SIZE))
        .order_by(ranked.c.count.desc(), ranked.c.family, ranked.c.rank)
    )).all()
    groups = {row.family: row.count for row in rows}
    selected = family if family in groups else next(iter(groups), "")
    matches = [row for row in rows if row.family == selected]
    count = int(matches[0].total) if matches else 0
    page = min(max(1, page), max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE))
    cites = [(row.revision_id, row.ordinal, None) for row in matches if row.rank <= count]
    return groups, selected, count, page, cites
