"""Submit an Engineering Knowledge Pack draft for human review, and tell whether a submission still holds."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import (
    EngineeringKnowledgePackItem,
    EngineeringKnowledgePackSource,
    EngineeringKnowledgePackVersion,
)
from .manifest_export import export_engineering_knowledge_manifest
from .pack_access import PackActor, bind_to_workspace, lock_editable_version
from .pack_draft_items import pack_item_content_error
from .pack_evaluation import evaluate_pack_for_coding_agent, run_adversarial_pack_review
from .pack_evidence import PackEvidence, load_pack_evidence
from .pack_lookup import find_draft_version_id

_NAMED_KEYS = 10
# Rows written together with the submission carry timestamps of the same moment, not of a later change.
_SAME_WRITE = timedelta(seconds=1)


async def submit_pack_draft(
    db: AsyncSession, actor: PackActor, *, identifier: str, minimum_items: int, notes: str = ""
) -> dict[str, Any]:
    pack, version = await lock_editable_version(db, actor, await find_draft_version_id(db, actor, identifier))
    items = (
        await db.execute(
            select(EngineeringKnowledgePackItem).where(EngineeringKnowledgePackItem.pack_version_id == version.id)
        )
    ).scalars().all()
    sources = (
        await db.execute(
            select(EngineeringKnowledgePackSource).where(EngineeringKnowledgePackSource.pack_version_id == version.id)
        )
    ).scalars().all()
    evidence = await load_pack_evidence(db, pack=pack, version=version)
    blockers = [
        *_item_blockers(items, minimum_items),
        *_evidence_blockers(items, evidence),
        *_source_blockers(items, sources),
        *_build_review_blockers(version, items),
    ]
    bind_to_workspace(actor, version)
    version.status = "draft" if blockers else "pending_review"
    version.quality_status = "blocked" if blockers else "passed"
    version.quality_report = {
        "item_count": len(items),
        "minimum_item_count": minimum_items,
        "source_count": len(sources),
        "archived_source_count": sum(1 for source in sources if _is_archived(source)),
        "item_evidence_complete_count": sum(1 for item in items if _has_source_uri(item)),
        "quality_status": version.quality_status,
        "blockers": blockers,
        "finalized_by": "agent",
    }
    if notes:
        version.notes = notes
    if version.manifest and not blockers:
        # The reviewer reads the submitted items and their citations, not the ones the build started with.
        version.manifest = await export_engineering_knowledge_manifest(db, pack_version=version)
    await db.flush()
    return {
        "pack_version_id": version.id,
        "status": version.status,
        "quality_status": version.quality_status,
        "item_count": len(items),
        "blockers": blockers,
        "message": (
            "Draft has blockers and was not submitted for review."
            if blockers
            else "Draft submitted for review — a human must approve before it is published."
        ),
    }


def changed_after_submission(version: EngineeringKnowledgePackVersion) -> bool:
    # Stored submissions may carry edits made after them: submitted versions were editable before.
    if version.updated_at is None:
        return True
    changes = [row.updated_at for row in (*version.items, *version.sources) if row.updated_at is not None]
    return bool(changes) and max(changes) > version.updated_at + _SAME_WRITE


def _item_blockers(items: Sequence[EngineeringKnowledgePackItem], minimum_items: int) -> list[str]:
    blockers = []
    if len(items) < minimum_items:
        blockers.append(
            f"Engineering Knowledge Pack requires at least {minimum_items} reviewable items; found {len(items)}."
        )
    return blockers + _named_blockers(
        ("Knowledge items must contain substantive source-backed content, not placeholders",
         (item.item_key for item in items if pack_item_content_error(str(item.content or "")))),
        ("Knowledge items must include source_uri evidence",
         (item.item_key for item in items if not _has_source_uri(item))),
        ("Knowledge items must include retrieval triggers",
         (item.item_key for item in items if not item.triggers)),
        ("Knowledge items must include version_scope",
         (item.item_key for item in items if not item.version_scope)),
        ("Knowledge items must link to Evidence Ledger facts",
         (item.item_key for item in items if not dict(item.item_metadata or {}).get("evidence_fact_ids"))),
    )


def _evidence_blockers(items: Sequence[EngineeringKnowledgePackItem], evidence: PackEvidence) -> list[str]:
    # Stored citations are judged again: a source can age or change between the citation and the submission.
    unproven, unlinked = [], []
    for item in items:
        fact_ids = dict(item.item_metadata or {}).get("evidence_fact_ids")
        if not fact_ids:
            continue
        if not evidence.proves(fact_ids):
            unproven.append(item.item_key)
        elif item.source_id not in {evidence.sources[fact_id].id for fact_id in fact_ids}:
            unlinked.append(item.item_key)
    return _named_blockers(
        ("Cited Evidence Ledger facts must belong to this pack version and match its current archived sources",
         unproven),
        ("Knowledge items must link to a source of the facts they cite", unlinked),
        # A published version offers its whole ledger, so a fact nobody cites has to hold as well.
        ("Every Evidence Ledger fact must still match its archived source; build the pack again to archive it anew",
         evidence.outdated),
    )


def _build_review_blockers(
    version: EngineeringKnowledgePackVersion, items: Sequence[EngineeringKnowledgePackItem]
) -> list[str]:
    # A draft that a build left behind passes the build's own review with its present items, or stays a draft.
    manifest = dict(version.manifest or {})
    if not manifest.get("evidence_ledger"):
        return []
    judged = {
        "items": list(items),
        "evidence_ledger": list(manifest["evidence_ledger"]),
        "coverage_matrix": dict(manifest.get("coverage_matrix") or {}),
    }
    reviews = {
        "coding_agent_evaluation": evaluate_pack_for_coding_agent(**judged),
        "adversarial_review": run_adversarial_pack_review(**judged),
    }
    version.manifest = {**manifest, **reviews}
    return [
        f"The {name.replace('_', ' ')} of the build must pass: {'; '.join(review['blockers'][:_NAMED_KEYS])}"
        for name, review in reviews.items()
        if review["blockers"]
    ]


def _source_blockers(
    items: Sequence[EngineeringKnowledgePackItem], sources: Sequence[EngineeringKnowledgePackSource]
) -> list[str]:
    archived_ids = {source.id for source in sources if _is_archived(source)}
    return _named_blockers(
        ("Sources must be locally archived with raw, parsed, and evidence artifacts",
         (source.source_key for source in sources if source.id not in archived_ids)),
        ("Sources must use canonical HTTP(S) reference URLs, not tool-internal URIs",
         (source.source_key for source in sources
          if urlsplit(str(source.source_uri or "")).scheme not in {"http", "https"})),
        ("Sources must pass source audit before finalizing",
         (source.source_key for source in sources if _audit_status(source) not in {"accepted", "limited"})),
        ("Knowledge items must link to an archived source row",
         (item.item_key for item in items if item.source_id not in archived_ids)),
    )


def _named_blockers(*findings: tuple[str, Iterable[str]]) -> list[str]:
    named = ((rule, sorted(keys)) for rule, keys in findings)
    return [f"{rule}: {', '.join(keys[:_NAMED_KEYS])}" for rule, keys in named if keys]


def _has_source_uri(item: EngineeringKnowledgePackItem) -> bool:
    return bool(str(dict(item.item_metadata or {}).get("source_uri") or "").strip())


def _is_archived(source: EngineeringKnowledgePackSource) -> bool:
    return bool(
        source.checksum and source.raw_archive_path and source.parsed_archive_path and source.evidence_archive_path
    )


def _audit_status(source: EngineeringKnowledgePackSource) -> str:
    return str(dict(source.source_metadata or {}).get("source_audit", {}).get("status") or "")


__all__ = ["changed_after_submission", "submit_pack_draft"]
