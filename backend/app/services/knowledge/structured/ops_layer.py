"""The operations layer of one record revision."""

from __future__ import annotations

from ..adapters.provider_hooks import record_providers
from .facts import Extraction
from .sources import Candidate, current_revisions, load_span_inputs
from .texts import SpanIndex, read_revision_text
from .tickets import scoped_patterns

EXTRACTOR = "ops-rules"


async def select_operations(context) -> list[Candidate]:
    profile = context.profile
    if not profile.ops_connector_kinds:
        return []
    return await current_revisions(
        context.db, context.project_id,
        source_key_prefixes=tuple(f"{kind}." for kind in profile.ops_connector_kinds),
    )


async def extract_operations(context, candidate: Candidate) -> tuple[str, Extraction]:
    patterns = await scoped_patterns(context)
    index = SpanIndex.of(await load_span_inputs(context.db, context.project_id, candidate.revision_id))
    text = await read_revision_text(context, candidate)
    kind = candidate.source_key.split(".", 1)[0]
    records = record_providers().get(kind)
    if records:
        return EXTRACTOR, records.extract(text, index.at_offset, context.profile, patterns)
    extraction = Extraction()
    extraction.warn("record_kind_unknown")
    return EXTRACTOR, extraction


__all__ = ["EXTRACTOR", "extract_operations", "select_operations"]
