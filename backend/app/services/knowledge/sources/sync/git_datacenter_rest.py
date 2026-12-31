"""Read a pinned Data Center tree with a linked OIDC connection."""

from __future__ import annotations

import asyncio
import json
import os
from urllib.parse import quote

import httpx

from ....connector_auth.oidc_client_credentials import OidcTokenError
from ....connector_auth.oidc_token_cache import access_token, invalidate
from ....outbound_egress import CONNECTION_BITBUCKET, EgressRefusedError, egress_transport
from ....repository_hosts import SHA, BitbucketDataCenterHost
from .contract import (
    REASON_EGRESS_REFUSED,
    REASON_REPOSITORY_TOO_LARGE,
    REASON_SOURCE_CONTRACT_VIOLATION,
    REASON_SOURCE_UNAUTHORIZED,
    REASON_SOURCE_UNAVAILABLE,
    ConnectorError,
)
from .git_clone import GitCloneReader
from .git_config import GitScope
from .git_http import HostStatusError
from .git_rest_scan import scan
from .git_snapshot import (
    MAX_ARCHIVE_ENTRIES,
    MAX_DECLARED_BYTES,
    MAX_KEPT_BYTES,
    OUTCOME_SKIPPED_TOO_LARGE,
    SnapshotEntry,
    classify_content,
    classify_path,
)


def use_rest(reader: GitCloneReader) -> bool:
    return (os.getenv("OCTRYX_BITBUCKET_DC_OIDC_REST") == "true"
            and not reader.git_token and reader.credential.oidc is not None)


class _Tree:
    def __init__(self, client: httpx.AsyncClient, base: str, reader: GitCloneReader):
        self.client = client
        self.base = base
        self.reader = reader
        self.total = 0

    async def get(self, path: str, byte_limit: int, /, **params: str) -> bytes | None:
        oidc = self.reader.credential.oidc
        assert oidc is not None
        for attempt in range(2):
            token = await access_token(oidc, transport=self.reader.oidc_transport)
            headers = {"Authorization": f"Bearer {token}", "Accept-Encoding": "identity"}
            async with self.client.stream("GET", self.base + path, params=params, headers=headers) as response:
                if response.status_code == 401 and not attempt:
                    invalidate(oidc)
                    continue
                if response.status_code != 200:
                    raise HostStatusError(response.status_code)
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    self.total += len(chunk)
                    if self.total > MAX_DECLARED_BYTES:
                        raise ConnectorError(REASON_REPOSITORY_TOO_LARGE)
                    if len(data) + len(chunk) > byte_limit:
                        return None
                    data.extend(chunk)
                return bytes(data)
        raise ConnectorError(REASON_SOURCE_UNAUTHORIZED)

    async def metadata(self, path: str, /, **params: str) -> dict:
        try:
            obj = json.loads(await self.get(path, 2 * 1024 * 1024, **params) or b"")
        except (ValueError, RecursionError):
            raise ConnectorError(REASON_SOURCE_CONTRACT_VIOLATION) from None
        if not isinstance(obj, dict):
            raise ConnectorError(REASON_SOURCE_CONTRACT_VIOLATION)
        return obj

    async def paths(self, sha: str) -> list[str]:
        paths: set[str] = set()
        start = 0
        while True:
            page = await self.metadata("/files", at=sha, start=str(start), limit="500")
            values = page.get("values")
            if (not isinstance(values, list) or page.get("size", len(values)) != len(values)
                    or page.get("start", start) != start or type(page.get("isLastPage")) is not bool):
                raise ConnectorError(REASON_SOURCE_CONTRACT_VIOLATION)
            for path in values:
                if not isinstance(path, str) or not path or path in paths:
                    raise ConnectorError(REASON_SOURCE_CONTRACT_VIOLATION)
                paths.add(path)
                if len(paths) > MAX_ARCHIVE_ENTRIES:
                    raise ConnectorError(REASON_REPOSITORY_TOO_LARGE)
            if page["isLastPage"]:
                return sorted(paths)
            following = page.get("nextPageStart")
            if not values or type(following) is not int or following <= start:
                raise ConnectorError(REASON_SOURCE_CONTRACT_VIOLATION)
            start = following

    async def snapshot(self, scope: GitScope, sha: str) -> tuple[SnapshotEntry, ...]:
        entries = []
        kept = count = 0
        for path in await self.paths(sha):
            entry = classify_path(path, scope.limits)
            if entry is None:
                data = await self.get("/raw/" + quote(path, safe="/"), scope.limits.max_file_bytes, at=sha)
                entry = (SnapshotEntry(path, OUTCOME_SKIPPED_TOO_LARGE) if data is None
                         else classify_content(path, data))
                if entry.skip is None:
                    count += 1
                    kept += len(entry.data or b"")
                    if kept > MAX_KEPT_BYTES or count > scope.limits.max_files:
                        raise ConnectorError(REASON_REPOSITORY_TOO_LARGE)
            entries.append(entry)
        binary = os.getenv("OCTRYX_BITBUCKET_DC_GITLEAKS")
        if binary:
            return await asyncio.to_thread(scan, binary, entries)
        return tuple(entries)


async def read_rest(host: BitbucketDataCenterHost, scope: GitScope, reader: GitCloneReader,
                    commit: str | None) -> tuple[str, tuple[SnapshotEntry, ...]]:
    project, slug = scope.location.path.split("/")
    base = f"{host.api_base}/projects/{project}/repos/{slug}"
    try:
        async with asyncio.timeout(900), httpx.AsyncClient(
            transport=egress_transport(CONNECTION_BITBUCKET), timeout=reader.timeout_seconds, follow_redirects=False,
        ) as client:
            tree = _Tree(client, base, reader)
            if commit is None:
                commit = (await tree.metadata("/commits/" + quote(scope.ref, safe=""))).get("id")
            if not isinstance(commit, str) or not SHA.fullmatch(commit):
                raise ConnectorError(REASON_SOURCE_CONTRACT_VIOLATION)
            return commit, await tree.snapshot(scope, commit)
    except EgressRefusedError:
        raise ConnectorError(REASON_EGRESS_REFUSED) from None
    except OidcTokenError:
        raise ConnectorError(REASON_SOURCE_UNAUTHORIZED) from None
    except (httpx.HTTPError, TimeoutError):
        raise ConnectorError(REASON_SOURCE_UNAVAILABLE) from None
