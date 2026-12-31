"""Product scope for repository revisions. The sync owns the scope, the ledger owns the immutable bytes."""

from __future__ import annotations

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .....models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PROJECT_REVISION,
    OUTBOX_STATE_APPLIED,
    OUTBOX_STATE_CLAIMED,
    KnowledgeEvidenceSource,
    KnowledgeProjectionOutboxEntry,
    KnowledgeRevisionScope,
    KnowledgeSourceHead,
    KnowledgeSourceRevision,
)
from .....models.project.knowledge_source_sync import (
    CONNECTOR_KIND_GIT_REPOSITORY,
    ITEM_STATE_INGESTED,
    KnowledgeSourceConnector,
    KnowledgeSourceSyncItem,
)
from ...ledger.errors import InvalidEvidenceRequestError
from ...ledger.obligations import ensure_projection
from ..scope import MAX_PRODUCTS, normalize_products


def connector_products(row: KnowledgeSourceConnector) -> tuple[str, ...]:
    configured = tuple(row.products or ())
    if row.kind != CONNECTOR_KIND_GIT_REPOSITORY or len(configured) >= MAX_PRODUCTS:
        return configured
    remote = str((row.scope or {}).get("remote") or "").rstrip("/")
    name = remote.rsplit("/", 1)[-1].lower().removesuffix(".git")
    slug = re.sub("[^a-z0-9-]+", "-", name).strip("-")
    if not slug or len(slug) > 40:
        suffix = hashlib.sha256(name.encode()).hexdigest()[:10]
        slug = f"{slug[:29] or 'repo'}-{suffix}"
    return normalize_products((*configured, slug)) if name else configured


def _wanted_scopes(project_id: str, connector_id: str):
    item, head, revision = KnowledgeSourceSyncItem, KnowledgeSourceHead, KnowledgeSourceRevision
    source, scope = KnowledgeEvidenceSource, KnowledgeRevisionScope
    return (
        select(revision.id, scope)
        .select_from(item)
        .join(source, (source.id == item.source_id) & (source.source_key == item.source_key))
        .join(head, head.source_id == source.id)
        .join(revision, (revision.id == head.wanted_revision_id) & (revision.source_id == source.id))
        .outerjoin(scope, (scope.revision_id == revision.id) & (scope.project_id == project_id))
        .where(item.connector_id == connector_id, item.state == ITEM_STATE_INGESTED, item.project_id == project_id,
               source.project_id == project_id, head.project_id == project_id, revision.project_id == project_id)
        .execution_options(populate_existing=True)
    )


async def refresh_repository_products(
    db: AsyncSession, *, project_id: str, connector_id: str, batch_size: int | None = None
) -> dict[str, int]:
    if batch_size is not None and (type(batch_size) is not int or batch_size < 1):
        raise InvalidEvidenceRequestError()
    connector = await db.scalar(select(KnowledgeSourceConnector).where(
        KnowledgeSourceConnector.project_id == project_id, KnowledgeSourceConnector.id == connector_id,
        KnowledgeSourceConnector.kind == CONNECTOR_KIND_GIT_REPOSITORY,
    ).with_for_update().execution_options(populate_existing=True))
    if connector is None:
        raise InvalidEvidenceRequestError()
    products, version = list(connector_products(connector)), connector.version
    scopes = {
        revision_id: scope for revision_id, scope in await db.execute(_wanted_scopes(project_id, connector_id))
        if scope is None or scope.products != products or scope.version != version
    }
    if not scopes:
        return {"updated": 0, "busy": 0}

    # Fence the projection before changing its inputs. An active worker may already have read the old scope.
    entry = KnowledgeProjectionOutboxEntry
    # Prefer unclaimed rows so a busy worker cannot starve a bounded maintenance batch.
    query = select(entry).where(
        entry.project_id == project_id, entry.revision_id.in_(scopes),
        entry.operation == OUTBOX_OPERATION_PROJECT_REVISION,
    ).order_by(entry.state == OUTBOX_STATE_CLAIMED, entry.id).limit(batch_size).with_for_update()
    updated = busy = 0
    for obligation in await db.scalars(query.execution_options(populate_existing=True)):
        if obligation.state == OUTBOX_STATE_CLAIMED:
            busy += 1
            continue
        scope = scopes[obligation.revision_id]
        if scope is None:
            scope = KnowledgeRevisionScope(project_id=project_id, revision_id=obligation.revision_id)
            db.add(scope)
        scope.products, scope.version = products, version
        if obligation.state == OUTBOX_STATE_APPLIED:
            await ensure_projection(db, project_id, obligation.revision_id)
        else:
            # A partially written projection must restart at the first span, even after governed recovery.
            obligation.projected_through_ordinal = 0
        updated += 1
    await db.flush()
    return {"updated": updated, "busy": busy}
