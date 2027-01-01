"""Which ledger sources a stored reference names. Four forms link a source: an evidence key, a source URL, a source key
and a connector label (``<connector kind>:<external id>``)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    KnowledgeEvidenceSource,
    KnowledgeEvidenceSpan,
    KnowledgeSourceRevision,
    KnowledgeSourceRevisionOrigin,
)
from ....models.project.knowledge_source_acl import KnowledgeSourceAcl
from ....models.project.knowledge_source_sync import KnowledgeSourceConnector, KnowledgeSourceSyncItem

_EVIDENCE_KEY = re.compile(r"[0-9a-f-]{32,64}:[1-9][0-9]{0,9}")
_CHUNK = 400
# reference -> the (Workspace id, source key) pairs it names
SourceNames = dict[str, set[tuple[str, str]]]


def is_evidence_key(ref: str) -> bool:
    return _EVIDENCE_KEY.fullmatch(ref) is not None


def always_links_a_source(ref: str) -> bool:
    # These forms exist only as links: without a ledger record (deleted source) they are denied, not independent.
    return is_evidence_key(ref) or ref.startswith(("http://", "https://"))


def _chunks(values: Iterable) -> Iterator[list]:
    ordered = sorted(values)
    for start in range(0, len(ordered), _CHUNK):
        yield ordered[start : start + _CHUNK]


async def named_sources(db: AsyncSession, refs: Iterable[str], projects: frozenset[str] | None) -> SourceNames:
    names: SourceNames = defaultdict(set)
    source, revision, origin = KnowledgeEvidenceSource, KnowledgeSourceRevision, KnowledgeSourceRevisionOrigin
    item, connector = KnowledgeSourceSyncItem, KnowledgeSourceConnector

    async def collect(statement, project_column) -> None:
        if projects is not None:
            statement = statement.where(project_column.in_(projects))
        for ref, project_id, source_key in (await db.execute(statement)).all():
            names[ref].add((project_id, source_key))

    keys = {ref for ref in refs if is_evidence_key(ref)}
    urls = {ref for ref in refs if ref not in keys and always_links_a_source(ref)}
    labels = set(refs) - keys - urls
    for chunk in _chunks(keys):
        await collect(
            select(KnowledgeEvidenceSpan.evidence_key, source.project_id, source.source_key)
            .join(revision, revision.id == KnowledgeEvidenceSpan.revision_id)
            .join(source, source.id == revision.source_id)
            .where(KnowledgeEvidenceSpan.evidence_key.in_(chunk)),
            source.project_id,
        )
    for chunk in _chunks(urls):
        await collect(
            select(origin.source_url, source.project_id, source.source_key)
            .join(revision, revision.id == origin.revision_id)
            .join(source, source.id == revision.source_id)
            .where(origin.source_url.in_(chunk)),
            source.project_id,
        )
    for chunk in _chunks(labels):
        for table in (source, KnowledgeSourceAcl, item):
            # A restricted or withheld source keeps its permission record while it has no ledger row.
            await collect(
                select(table.source_key, table.project_id, table.source_key).where(table.source_key.in_(chunk)),
                table.project_id,
            )
    pairs = {tuple(label.split(":", 1)) for label in labels if ":" in label}
    for chunk in _chunks(pairs):
        await collect(
            select(connector.kind + ":" + item.external_id, item.project_id, item.source_key)
            .join(connector, connector.id == item.connector_id)
            .where(tuple_(connector.kind, item.external_id).in_(chunk)),
            item.project_id,
        )
    return dict(names)


__all__ = ["SourceNames", "always_links_a_source", "is_evidence_key", "named_sources"]
