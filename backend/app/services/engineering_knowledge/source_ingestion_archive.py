"""Fetching, archiving and parsing source payloads for Engineering Knowledge packs."""

from __future__ import annotations

import asyncio
import hashlib
import json
import mimetypes
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from ..document_ingestion.parse import parse_document_file
from .archive_store import archive_engineering_content
from .source_ingestion_specs import EngineeringKnowledgeSourceSpec

_REDACTED_HEADER_NAMES = {"authorization", "proxy-authorization", "set-cookie", "set-cookie2"}


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _archive_json(directory: str, name: str, payload: Any, *, archive_base_path: Path) -> str:
    content = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    return archive_engineering_content(
        directory, name, content, content_type="application/json", archive_base_path=archive_base_path
    )


def _safe_headers(headers: Any) -> dict[str, str]:
    safe: dict[str, str] = {}
    for key, value in dict(headers or {}).items():
        normalized = str(key or "").lower().strip()
        if not normalized or normalized in _REDACTED_HEADER_NAMES:
            continue
        safe[normalized] = str(value or "")[:500]
    return safe


def _resolve_local_path(source_uri: str, allowed_roots: list[Path]) -> Path:
    parsed = urlsplit(source_uri)
    raw_path = parsed.path if parsed.scheme == "file" else source_uri
    candidate = Path(raw_path).expanduser().resolve()
    if not candidate.is_file():
        raise FileNotFoundError(raw_path)
    roots = [root.expanduser().resolve() for root in allowed_roots]
    if not roots or not any(root == candidate or root in candidate.parents for root in roots):
        raise ValueError("Local engineering knowledge sources must stay inside an allowed root")
    return candidate


def _source_file_name(spec: EngineeringKnowledgeSourceSpec, media_type: str = "") -> str:
    parsed_name = Path(urlsplit(spec.source_uri).path).name or spec.source_key
    suffix = Path(parsed_name).suffix
    if not suffix and media_type:
        suffix = mimetypes.guess_extension(media_type.split(";", 1)[0].strip()) or ""
    return f"{spec.source_key}{suffix or '.bin'}"


def _source_media_type(spec: EngineeringKnowledgeSourceSpec, response_headers: dict[str, str] | None = None) -> str:
    content_type = str((response_headers or {}).get("content-type") or "").strip()
    if content_type:
        return content_type
    return mimetypes.guess_type(_source_file_name(spec))[0] or "application/octet-stream"


async def _fetch_url(
    spec: EngineeringKnowledgeSourceSpec,
    *,
    max_download_bytes: int,
) -> tuple[bytes, str, dict[str, str]]:
    parsed = urlsplit(spec.source_uri)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported source URI scheme: {parsed.scheme or '(none)'}")
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        response = await client.get(spec.source_uri, headers={"User-Agent": "Octryx/1.0"})
        response.raise_for_status()
    payload = response.content
    if len(payload) > max_download_bytes:
        raise ValueError(f"Engineering knowledge source exceeds max_download_bytes={max_download_bytes}")
    return payload, str(response.url), _safe_headers(response.headers)



async def _archive_and_parse_payload(
    payload: bytes,
    *,
    archive_base_path: Path,
    raw_relative_dir: str,
    file_name: str,
    parsed_relative_dir: str,
    media_type: str,
) -> tuple[str, str | None, bool]:
    # The parser writes to a scratch folder: its text has no archive path before it is complete.
    with tempfile.TemporaryDirectory(prefix="octryx-engineering-archive-") as temp_dir:
        scratch = Path(temp_dir).resolve()
        raw_file, parsed_dir = scratch / "raw" / file_name, scratch / "parsed"
        raw_file.parent.mkdir(parents=True)
        parsed_dir.mkdir()
        raw_file.write_bytes(payload)
        parsed = await asyncio.to_thread(parse_document_file, raw_file, parsed_dir=parsed_dir, media_type=media_type)
        raw_path = archive_engineering_content(
            raw_relative_dir,
            file_name,
            payload,
            content_type=media_type or "application/octet-stream",
            archive_base_path=archive_base_path,
        )
        parsed_path = None
        if parsed.parsed_path.exists():
            parsed_path = archive_engineering_content(
                parsed_relative_dir,
                parsed.parsed_path.name,
                parsed.parsed_path.read_bytes(),
                content_type="text/plain",
                archive_base_path=archive_base_path,
            )
        return raw_path, parsed_path, parsed.success
