"""Durable archive storage for Engineering Knowledge source artifacts."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Any

from ..artifact_store import service as artifact_store
from ..artifact_store.objects import object_exists, read_object, write_object
from .archive_paths import default_engineering_knowledge_archive_base_path


def engineering_archive_backend() -> str:
    return artifact_store.artifact_store_backend()


def engineering_archive_object_key(relative_path: str) -> str:
    path = _normalize_relative_path(relative_path)
    prefix = artifact_store.artifact_store_prefix()
    return f"{prefix}/{path}" if prefix else path


def engineering_archive_filesystem_path(relative_path: str, *, archive_base_path: Path | None = None) -> Path:
    base_path = (
        archive_base_path.expanduser().resolve()
        if archive_base_path
        else default_engineering_knowledge_archive_base_path()
    )
    return base_path / _normalize_relative_path(relative_path)


def write_engineering_archive_bytes(
    relative_path: str,
    payload: bytes,
    *,
    content_type: str = "application/octet-stream",
    archive_base_path: Path | None = None,
    s3_client_factory=None,
    gcs_client_factory=None,
) -> str:
    normalized = _normalize_relative_path(relative_path)
    if engineering_archive_backend() == "filesystem":
        _replace_file(engineering_archive_filesystem_path(normalized, archive_base_path=archive_base_path), payload)
        return normalized
    write_object(
        engineering_archive_object_key(normalized),
        payload,
        content_type=content_type,
        s3_client_factory=s3_client_factory,
        gcs_client_factory=gcs_client_factory,
    )
    return normalized


def archive_engineering_content(
    directory: str,
    name: str,
    payload: bytes,
    *,
    content_type: str = "application/octet-stream",
    archive_base_path: Path | None = None,
) -> str:
    # The content names its own folder: other content never lands on a path a committed row points to, so a rollback
    # leaves every archived source as its row describes it.
    path = f"{directory}/{hashlib.sha256(payload).hexdigest()}/{name}"
    return write_engineering_archive_bytes(
        path, payload, content_type=content_type, archive_base_path=archive_base_path
    )


def _replace_file(target: Path, payload: bytes) -> None:
    # A reader, or a crash in between, meets the whole old file or the whole new one.
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".{uuid.uuid4().hex}.partial")
    try:
        partial.write_bytes(payload)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def read_engineering_archive_bytes(
    relative_path: str,
    *,
    archive_base_path: Path | None = None,
    s3_client_factory=None,
    gcs_client_factory=None,
) -> bytes:
    normalized = _normalize_relative_path(relative_path)
    if engineering_archive_backend() == "filesystem":
        return engineering_archive_filesystem_path(normalized, archive_base_path=archive_base_path).read_bytes()
    return read_object(
        engineering_archive_object_key(normalized),
        s3_client_factory=s3_client_factory,
        gcs_client_factory=gcs_client_factory,
    )


def read_engineering_archive_text(relative_path: str, *, archive_base_path: Path | None = None) -> str:
    return read_engineering_archive_bytes(relative_path, archive_base_path=archive_base_path).decode(
        "utf-8",
        errors="replace",
    )


def engineering_archive_exists(
    relative_path: str,
    *,
    archive_base_path: Path | None = None,
    s3_client_factory=None,
    gcs_client_factory=None,
) -> bool:
    normalized = _normalize_relative_path(relative_path)
    if engineering_archive_backend() == "filesystem":
        return engineering_archive_filesystem_path(normalized, archive_base_path=archive_base_path).is_file()
    try:
        return object_exists(
            engineering_archive_object_key(normalized),
            s3_client_factory=s3_client_factory,
            gcs_client_factory=gcs_client_factory,
        )
    except Exception:  # an unreachable or unconfigured store holds no usable archive
        return False


def _normalize_relative_path(value: Any) -> str:
    path = str(value or "").strip().replace("\\", "/").lstrip("/")
    if not path or path == "." or ".." in Path(path).parts:
        raise ValueError(f"Invalid Engineering Knowledge archive path: {value!r}")
    return Path(path).as_posix()
