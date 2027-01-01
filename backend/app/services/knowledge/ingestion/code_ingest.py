"""Workspace-authorized ingestion of one repository file as a code revision. Everything that can refuse runs before a
byte is written; stored bytes are redacted."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..access.authorization import AuthorizedWorkspace
from ..code.chunking import SYMBOL_INPUT_LIMIT, code_chunks
from ..code.redaction import redact_repository_text
from ..ledger.revisions import register_revision
from ..runtime import EvidenceRuntime
from ..sources.scope import normalize_products, normalize_version
from ..sources.source_url import normalize_source_url
from .media_types import PARSER_SANDBOX, resolve_text_native_media_type
from .publication import publish_object
from .spans import decode_text, normalize_display_title, normalize_source_key
from .text_ingest import MAX_TEXT_BYTES, IngestedSource, check_ingest_payload, ingested_source

logger = logging.getLogger(__name__)

CODE_PARSER_NAME = "code_chunker"
CODE_PARSER_VERSION = "2"
CODE_MEDIA_TYPE = "text/plain"


def _prepare(data, path, language):
    redacted = redact_repository_text(decode_text(data), path)
    spans, windowed = code_chunks(redacted.text, language, len(data))
    return redacted, spans, windowed


async def ingest_code_source(
    db: AsyncSession,
    *,
    runtime: EvidenceRuntime,
    authorized: AuthorizedWorkspace,
    source_key: object,
    display_title: object,
    data: bytes,
    created_by: str | None,
    source_url: object = None,
    source_changed_at: datetime | None = None,
    products: object = None,
    version: object = None,
    language: str | None = None,
    path: str | None = None,
) -> IngestedSource:
    check_ingest_payload(runtime, authorized, data, MAX_TEXT_BYTES)
    key = normalize_source_key(source_key)
    title = normalize_display_title(display_title)
    origin = normalize_source_url(source_url)
    scope_products = normalize_products(products)
    scope_version = normalize_version(version)
    media_type = resolve_text_native_media_type(CODE_MEDIA_TYPE, data)
    if len(data) > SYMBOL_INPUT_LIMIT:
        redacted, spans, windowed = await asyncio.to_thread(_prepare, data, path, language)
    else:
        redacted, spans, windowed = _prepare(data, path, language)

    stored = await publish_object(db, runtime=runtime, authorized=authorized, data=redacted.text.encode("utf-8"))
    revision = await register_revision(
        db,
        authorized=authorized,
        source_key=key,
        display_title=title,
        media_type=media_type,
        stored=stored,
        spans=spans,
        parser_name=CODE_PARSER_NAME,
        parser_version="3" if windowed else CODE_PARSER_VERSION,
        parser_sandbox=PARSER_SANDBOX,
        created_by=created_by,
        source_url=origin,
        source_changed_at=source_changed_at,
        products=scope_products,
        version=scope_version,
    )
    logger.info(
        "Knowledge code file ingested: created=%s spans=%d redactions=%d workspace=%s",
        revision.created,
        revision.span_count,
        redacted.redactions,
        authorized.project_id,
    )
    return ingested_source(revision, stored, key, media_type)


def prepared_code_text(data: bytes, path: str | None = None) -> str:
    # Lines unchanged: the repository index derives its elements from this exact text, so its lines are the cited lines.
    return redact_repository_text(decode_text(data), path).text


__all__ = ["CODE_PARSER_NAME", "CODE_PARSER_VERSION", "ingest_code_source", "prepared_code_text"]
