"""Write one knowledge item and its archived source evidence into an Engineering Knowledge Pack draft."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import (
    EngineeringKnowledgePack,
    EngineeringKnowledgePackItem,
    EngineeringKnowledgePackSource,
    EngineeringKnowledgePackVersion,
)
from .archive_paths import build_source_archive_paths
from .archive_store import archive_engineering_content
from .pack_access import PackAccessError, PackActor, bind_to_workspace, lock_editable_version
from .pack_drafts import discard_quality_result
from .pack_evidence import cite_evidence_facts, load_pack_evidence
from .pack_lookup import find_draft_version_id
from .source_ingestion_audit import audit_engineering_knowledge_source
from .source_ingestion_specs import EngineeringKnowledgeSourceSpec

_MIN_CONTENT_CHARS = 120
_PLACEHOLDERS = frozenset({"todo", "tbd", "placeholder", "n/a", "na"})
# Statements about the content an update replaces: they never carry over to the new content.
_CONTENT_METADATA = frozenset({"evidence_fact_ids", "generated_by"})


@dataclass(frozen=True, slots=True)
class PackItemInput:
    item_key: str
    title: str
    content: str
    summary: str = ""
    source_uri: str = ""
    trust_tier: str = "official"
    tags: list[Any] = field(default_factory=list)
    triggers: list[Any] = field(default_factory=list)
    version_scope: dict[str, Any] = field(default_factory=dict)
    retrieval_priority: str = "normal"
    retrieval_rank: int = 100
    evidence_fact_ids: tuple[str, ...] = ()


def pack_item_content_error(content: str) -> str:
    text = str(content or "").strip()
    if " ".join(text.lower().split()) in _PLACEHOLDERS:
        return "content must be substantive; placeholder values like TODO are not allowed"
    if len(text) < _MIN_CONTENT_CHARS:
        return f"content must be at least {_MIN_CONTENT_CHARS} characters of source-backed guidance"
    return ""


async def save_pack_item(
    db: AsyncSession, actor: PackActor, *, identifier: str, entry: PackItemInput
) -> dict[str, Any]:
    pack, version = await lock_editable_version(db, actor, await find_draft_version_id(db, actor, identifier))
    source, metadata = await _item_evidence(db, pack=pack, version=version, entry=entry)
    item = (
        await db.execute(
            select(EngineeringKnowledgePackItem).where(
                EngineeringKnowledgePackItem.pack_version_id == version.id,
                EngineeringKnowledgePackItem.item_key == entry.item_key,
            )
        )
    ).scalar_one_or_none()
    updated = item is not None
    if item is None:
        item = EngineeringKnowledgePackItem(
            id=str(uuid.uuid4()), pack_version_id=version.id, item_key=entry.item_key, item_metadata={}
        )
        db.add(item)
    if source is not None:
        item.source_id = source.id
    for name in ("title", "content", "summary", "tags", "triggers", "version_scope", "retrieval_priority",
                 "retrieval_rank"):
        setattr(item, name, getattr(entry, name))
    kept = {name: value for name, value in dict(item.item_metadata or {}).items() if name not in _CONTENT_METADATA}
    item.item_metadata = {**kept, **metadata}
    bind_to_workspace(actor, version)
    discard_quality_result(version)
    await db.flush()
    return {"item_id": item.id, "item_key": entry.item_key, "pack_version_id": version.id, "updated": updated}


async def _item_evidence(
    db: AsyncSession,
    *,
    pack: EngineeringKnowledgePack,
    version: EngineeringKnowledgePackVersion,
    entry: PackItemInput,
) -> tuple[EngineeringKnowledgePackSource | None, dict[str, Any]]:
    if entry.evidence_fact_ids:
        # Cited facts name their archived sources themselves; the caller's own trust tier does not count for them.
        evidence = await load_pack_evidence(db, pack=pack, version=version)
        sources = cite_evidence_facts(evidence, entry.evidence_fact_ids, source_uri=entry.source_uri)
        return sources[0], {
            "trust_tier": sources[0].trust_tier,
            "source_uri": sources[0].source_uri,
            "evidence": [_evidence_metadata(source) for source in sources],
            "evidence_fact_ids": list(entry.evidence_fact_ids),
        }
    if not entry.source_uri:
        return None, {"trust_tier": entry.trust_tier}
    source = await _upsert_source(db, pack=pack, version=version, entry=entry)
    return source, {
        "trust_tier": entry.trust_tier, "source_uri": entry.source_uri, "evidence": [_evidence_metadata(source)],
    }


async def _replaceable_source(
    db: AsyncSession, version: EngineeringKnowledgePackVersion, source_key: str
) -> EngineeringKnowledgePackSource | None:
    source = (
        await db.execute(
            select(EngineeringKnowledgePackSource).where(
                EngineeringKnowledgePackSource.pack_version_id == version.id,
                EngineeringKnowledgePackSource.source_key == source_key,
            )
        )
    ).scalar_one_or_none()
    # The build marks each source it archived; overwriting one would replace fetched evidence with written text.
    if source is not None and "evidence_fact_ids" in dict(source.source_metadata or {}):
        raise PackAccessError(
            "source_archived_by_build",
            f"The pack build archived the source {source_key}; cite its facts with evidence_fact_ids or use "
            "another item_key.",
        )
    return source


async def _upsert_source(
    db: AsyncSession,
    *,
    pack: EngineeringKnowledgePack,
    version: EngineeringKnowledgePackVersion,
    entry: PackItemInput,
) -> EngineeringKnowledgePackSource:
    source_key = _source_key(entry)
    source = await _replaceable_source(db, version, source_key)
    audit = audit_engineering_knowledge_source(
        EngineeringKnowledgeSourceSpec(
            source_key=source_key,
            title=entry.title,
            source_uri=entry.source_uri,
            source_type=_source_type(entry.source_uri),
            trust_tier=entry.trust_tier,
            metadata={"target_versions": dict(version.target_versions or {})},
        ),
        target_versions=version.target_versions or {},
    )
    archive = _archive_source(pack_key=pack.key, version_number=version.version, source_key=source_key, entry=entry)
    if source is None:
        source = EngineeringKnowledgePackSource(
            id=str(uuid.uuid4()), pack_version_id=version.id, source_key=source_key,
            source_type=_source_type(entry.source_uri),
        )
        db.add(source)
    source.title = entry.title
    source.source_uri = entry.source_uri
    source.trust_tier = entry.trust_tier
    source.fetch_status = "fetched"
    source.freshness_status = "fresh"
    for name, value in archive.items():
        setattr(source, name, value)
    source.source_metadata = {
        **dict(source.source_metadata or {}), "source_uri": entry.source_uri, "source_audit": audit.to_metadata(),
    }
    await db.flush()
    return source


def _archive_source(*, pack_key: str, version_number: int, source_key: str, entry: PackItemInput) -> dict[str, str]:
    paths = build_source_archive_paths(pack_slug=pack_key, pack_version=version_number, source_key=source_key)
    content = entry.content.encode("utf-8")
    stored = {
        "checksum": hashlib.sha256(content).hexdigest(),
        "raw_archive_path": archive_engineering_content(
            paths.raw, "content.md", content, content_type="text/markdown"
        ),
        "parsed_archive_path": archive_engineering_content(
            paths.parsed, "content.md", content, content_type="text/markdown"
        ),
    }
    evidence = {
        "source_key": source_key,
        "title": entry.title,
        "source_uri": entry.source_uri,
        "source_type": _source_type(entry.source_uri),
        "trust_tier": entry.trust_tier,
        "fetch_status": "fetched",
        "freshness_status": "fresh",
        **stored,
    }
    record = json.dumps(evidence, indent=2, ensure_ascii=False).encode("utf-8")
    evidence_path = archive_engineering_content(
        paths.evidence, "evidence.json", record, content_type="application/json"
    )
    return {**stored, "evidence_archive_path": evidence_path}


def _source_key(entry: PackItemInput) -> str:
    raw = entry.source_uri.rsplit("/", 1)[-1] or entry.source_uri
    slug = re.sub(r"[^a-z0-9._-]+", "-", raw.lower()).strip("-._")
    return f"{entry.item_key}-{re.sub(r'-{2,}', '-', slug)[:80] or 'source'}"


def _source_type(source_uri: str) -> str:
    if source_uri.startswith("context7://"):
        return "context7"
    if source_uri.startswith(("http://", "https://")):
        return "documentation"
    return "mcp" if source_uri.startswith("mcp://") else "external"


def _evidence_metadata(source: EngineeringKnowledgePackSource) -> dict[str, Any]:
    names = ("source_key", "title", "source_uri", "source_type", "trust_tier", "checksum", "raw_archive_path",
             "parsed_archive_path", "evidence_archive_path", "freshness_status", "fetch_status")
    audit = dict(source.source_metadata or {}).get("source_audit") or {}
    return {"source_id": source.id, **{name: getattr(source, name) for name in names}, "source_audit": dict(audit)}


__all__ = ["PackItemInput", "pack_item_content_error", "save_pack_item"]
