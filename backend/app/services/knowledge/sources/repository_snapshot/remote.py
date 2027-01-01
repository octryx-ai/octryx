"""The snapshot key and the links of one git repository."""

from __future__ import annotations

import hashlib
from typing import Any
from urllib.parse import quote

from ....platform_links import public_origin
from ....repository_hosts import RepositoryLocation
from ....repository_remote import (
    REASON_REMOTE_HAS_CREDENTIALS,
    REASON_REMOTE_INVALID,
    REASON_REMOTE_MISSING,
    RemoteRefusedError,
    parse_remote,
)


def snapshot_connector_key(location: RepositoryLocation) -> str:
    return "repo-" + hashlib.sha256(location.slug.lower().encode("utf-8")).hexdigest()[:12]


def platform_blob_url(
    origin: str | None,
    workspace_id: str,
    connector_key: str,
    commit: str,
    path: str,
    line: int | None = None,
    blob_sha: str | None = None,
) -> str | None:
    if not origin:
        return None
    url = (
        f"{origin}/api/v1/workspaces/{workspace_id}/knowledge/repositories/{connector_key}"
        f"/blob/{commit}/{quote(path, safe='/')}"
    )
    if blob_sha:
        url = f"{url}?blob={blob_sha}"
    return f"{url}#L{line}" if line else url


def repository_location_link(
    repository: Any, workspace_id: str, path: str, line: int, blob_sha: str | None = None
) -> str | None:
    link = repository.blob_link(path, line)
    if link is not None or not repository.head_commit:
        return link
    return platform_blob_url(
        public_origin(), workspace_id, repository.connector_key, repository.head_commit, path, line, blob_sha
    )


__all__ = [
    "REASON_REMOTE_HAS_CREDENTIALS",
    "REASON_REMOTE_INVALID",
    "REASON_REMOTE_MISSING",
    "RemoteRefusedError",
    "parse_remote",
    "platform_blob_url",
    "repository_location_link",
    "snapshot_connector_key",
]
