"""Evidence Ledger facts an item of a pack version may cite: written by the pack build from the sources it archived, and
still derived from that same archive today."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import EngineeringKnowledgePack, EngineeringKnowledgePackSource, EngineeringKnowledgePackVersion
from .archive_paths import default_engineering_knowledge_archive_base_path
from .archive_store import engineering_archive_exists, read_engineering_archive_bytes
from .evidence_ledger import build_evidence_ledger
from .pack_access import PackAccessError
from .pack_build_request import DEFAULT_FRESHNESS_POLICY
from .source_ingestion_audit import evaluate_source_freshness

MAX_CITED_FACTS = 20
_CURRENT_FRESHNESS = frozenset({"fresh", "warning"})
_PROVENANCE = ("claim", "source_id", "source_key", "source_uri")


@dataclass(frozen=True, slots=True)
class PackEvidence:
    # The source of every fact that holds today, by fact id.
    sources: dict[str, EngineeringKnowledgePackSource] = field(default_factory=dict)
    # Facts of this version whose archived source is outdated, changed or gone.
    outdated: frozenset[str] = frozenset()

    def proves(self, fact_ids: Any) -> bool:
        return isinstance(fact_ids, list) and all(
            isinstance(fact_id, str) and fact_id in self.sources for fact_id in fact_ids
        )


def parse_evidence_fact_ids(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(entry, str) and entry.strip() for entry in value):
        raise PackAccessError("evidence_fact_ids_invalid", "evidence_fact_ids must be a list of non-empty fact ids.")
    fact_ids = tuple(dict.fromkeys(entry.strip() for entry in value))
    if len(fact_ids) > MAX_CITED_FACTS:
        raise PackAccessError("evidence_fact_ids_invalid", f"An item cites at most {MAX_CITED_FACTS} facts.")
    return fact_ids


async def load_pack_evidence(
    db: AsyncSession, *, pack: EngineeringKnowledgePack, version: EngineeringKnowledgePackVersion
) -> PackEvidence:
    recorded = {
        str(fact["fact_id"]): fact
        for fact in dict(version.manifest or {}).get("evidence_ledger") or []
        if isinstance(fact, dict) and fact.get("fact_id") and fact.get("usable_for_pack") is True
    }
    if not recorded:
        return PackEvidence()
    named = {str(fact.get("source_key") or "") for fact in recorded.values()}
    sources = (
        await db.execute(
            select(EngineeringKnowledgePackSource).where(
                EngineeringKnowledgePackSource.pack_version_id == version.id,
                EngineeringKnowledgePackSource.source_key.in_(named),
            )
        )
    ).scalars().all()
    proven = {
        fact_id: source
        for source in sources
        if _is_current(source, {**DEFAULT_FRESHNESS_POLICY, **dict(pack.freshness_policy or {})})
        for fact_id, fact in _derived_facts(source, pack, version).items()
        if fact_id in recorded and all(recorded[fact_id].get(name) == fact[name] for name in _PROVENANCE)
    }
    return PackEvidence(sources=proven, outdated=frozenset(recorded.keys() - proven.keys()))


def cite_evidence_facts(
    evidence: PackEvidence, fact_ids: Sequence[str], *, source_uri: str = ""
) -> list[EngineeringKnowledgePackSource]:
    # The archived sources behind the cited facts, the one at source_uri first; anything unproven is refused.
    unknown = [fact_id for fact_id in fact_ids if fact_id not in evidence.sources and fact_id not in evidence.outdated]
    if unknown:
        raise PackAccessError(
            "evidence_fact_unknown",
            f"Not in the Evidence Ledger of this pack version: {_listed(unknown)}. Cite the evidence_facts that "
            "engineering_pack_get returns for this draft.",
            state="not_found",
        )
    outdated = [fact_id for fact_id in fact_ids if fact_id in evidence.outdated]
    if outdated:
        raise PackAccessError(
            "evidence_fact_outdated",
            f"The archived source no longer proves: {_listed(outdated)}. Build the pack again to archive it anew.",
        )
    sources = list({evidence.sources[fact_id].id: evidence.sources[fact_id] for fact_id in fact_ids}.values())
    if source_uri and all(source.source_uri != source_uri for source in sources):
        raise PackAccessError(
            "evidence_source_mismatch",
            f"None of the cited facts comes from {source_uri}; leave source_uri out or cite facts of that source.",
        )
    return sorted(sources, key=lambda source: source.source_uri != source_uri) if source_uri else sources


def _listed(fact_ids: Iterable[str]) -> str:
    return ", ".join(fact_id[:200] for fact_id in fact_ids)


def _derived_facts(
    source: EngineeringKnowledgePackSource, pack: EngineeringKnowledgePack, version: EngineeringKnowledgePackVersion
) -> dict[str, dict[str, Any]]:
    facts = build_evidence_ledger(
        sources=[source],
        archive_base_path=default_engineering_knowledge_archive_base_path(),
        stack_key=pack.stack_key,
        target_versions=dict(version.target_versions or {}),
    )
    return {fact["fact_id"]: fact for fact in facts}


def _is_current(source: EngineeringKnowledgePackSource, freshness_policy: dict[str, Any]) -> bool:
    if source.fetch_status != "fetched" or source.freshness_status not in _CURRENT_FRESHNESS:
        return False
    raw, record = _archived(source.raw_archive_path), _archived(source.evidence_archive_path)
    if raw is None or record is None or hashlib.sha256(raw).hexdigest() != source.checksum:
        return False
    fetched_at = _fetched_at(record, checksum=source.checksum)
    return evaluate_source_freshness(fetched_at=fetched_at, freshness_policy=freshness_policy) in _CURRENT_FRESHNESS


def _archived(path: str | None) -> bytes | None:
    return read_engineering_archive_bytes(path) if path and engineering_archive_exists(path) else None


def _fetched_at(record: bytes, *, checksum: str) -> datetime | None:
    try:
        evidence = json.loads(record)
        return datetime.fromisoformat(evidence["fetched_at"]) if evidence["checksum"] == checksum else None
    except (ValueError, KeyError, TypeError):
        return None


__all__ = ["MAX_CITED_FACTS", "PackEvidence", "cite_evidence_facts", "load_pack_evidence", "parse_evidence_fact_ids"]
