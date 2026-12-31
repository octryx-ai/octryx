"""Collect bounded file history through the same pinned connection as the archive."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import httpx
from octryx_code_intelligence.history import issue_references

from ....outbound_egress import CONNECTION_BITBUCKET, egress_transport
from ....repository_hosts import GITHUB, SHA, BitbucketDataCenterHost
from .git_datacenter_rest import _Tree, use_rest
from .git_github_history import read_github_histories
from .git_lineage import READ_ERRORS, attach_lineage


def file_history(page):
    commits = []
    for row in page["values"][:5]:
        if not SHA.fullmatch(row["id"]):
            raise ValueError("invalid commit")
        day = datetime.fromtimestamp(row["committerTimestamp"] / 1000, UTC).date()
        commits.append(
            dict(
                commit=row["id"],
                date=str(day),
                basis="file_history",
                references=issue_references(row.get("message") or ""),
            )
        )
    return {"commits": commits, "warnings": [] if page.get("isLastPage") else ["history_limit"]}


async def _read_file_histories(tree, sha, paths, results):
    async def load(path):
        page = await tree.metadata("/commits", until=sha, path=path, limit="5", followRenames="false")
        return file_history(page)

    for i in range(0, min(len(paths), 1000), 4):
        batch = paths[i : i + 4]
        responses = await asyncio.gather(*(load(p) for p in batch), return_exceptions=True)
        for path, value in zip(batch, responses, strict=True):
            if isinstance(value, READ_ERRORS):
                continue
            if isinstance(value, BaseException):
                raise value
            results[path] = value
        if i == 0 and not results:
            break


async def read_histories(scope, reader, sha, paths):
    location = scope.location
    if reader and location.host is GITHUB:
        return await read_github_histories(reader, location.path, sha, paths)
    if not reader or not isinstance(location.host, BitbucketDataCenterHost) or not use_rest(reader):
        return {}
    project, slug = location.path.split("/")
    base = f"{location.host.api_base}/projects/{project}/repos/{slug}"
    results = {}
    async with httpx.AsyncClient(
        transport=egress_transport(CONNECTION_BITBUCKET),
        timeout=reader.timeout_seconds,
        follow_redirects=False,
    ) as client:
        tree = _Tree(client, base, reader)
        try:
            async with asyncio.timeout(240):
                await _read_file_histories(tree, sha, paths, results)
        except TimeoutError:
            pass
        if results:
            await attach_lineage(tree, sha, results)  # has its own time limit, so it never costs a file history
    return results
