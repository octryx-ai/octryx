"""Bounded file history of a github.com snapshot, read with the same reader and token as its archive."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from urllib.parse import quote, urlencode

from octryx_code_intelligence.history import issue_references

from ....repository_hosts import GITHUB, SHA
from .git_http import GitHostReader, HostStatusError
from .git_lineage import READ_ERRORS

MAX_FILES = 500
MAX_ANONYMOUS_FILES = 20  # GitHub allows 60 anonymous requests an hour, and the sync itself needs some of them
MAX_COMMITS = 5
MAX_PAGE_BYTES = 1024 * 1024
TIMEOUT_SECONDS = 240
_PARALLEL = 4
# A refused token or a rate limit (403 or 429) applies to every further file too.
_REFUSED = (401, 403, 429)


def github_file_history(rows: object) -> dict:
    if not isinstance(rows, list) or not rows:
        raise ValueError("no history for a file of the snapshot")
    commits = []
    for row in rows[:MAX_COMMITS]:
        if not SHA.fullmatch(row["sha"]):
            raise ValueError("invalid commit")
        committed = datetime.fromisoformat(row["commit"]["committer"]["date"])
        commits.append(
            dict(
                commit=row["sha"],
                date=str(committed.astimezone(UTC).date()),
                basis="file_history",
                references=issue_references(row["commit"].get("message") or ""),
            )
        )
    return {"commits": commits, "warnings": ["history_limit"] if len(rows) > MAX_COMMITS else []}


async def _read(reader: GitHostReader, repository: str, sha: str, paths: list[str], results: dict[str, dict]) -> None:
    async def load(path: str) -> dict:
        # One row more than is kept shows whether older commits exist.
        query = urlencode({"sha": sha, "path": path, "per_page": MAX_COMMITS + 1}, quote_via=quote)
        url = f"{GITHUB.api_base}/repos/{repository}/commits?{query}"
        return github_file_history(await reader.json(url, max_bytes=MAX_PAGE_BYTES))

    for index in range(0, len(paths), _PARALLEL):
        batch = paths[index : index + _PARALLEL]
        values = await asyncio.gather(*(load(path) for path in batch), return_exceptions=True)
        for path, value in zip(batch, values, strict=True):
            if not isinstance(value, BaseException):
                results[path] = value
            elif not isinstance(value, READ_ERRORS):
                raise value
        refused = any(isinstance(value, HostStatusError) and value.status in _REFUSED for value in values)
        if refused or all(isinstance(value, BaseException) for value in values):
            return


async def read_github_histories(reader: GitHostReader, repository: str, sha: str, paths: list[str]) -> dict[str, dict]:
    results: dict[str, dict] = {}
    limit = MAX_FILES if reader.has_bearer else MAX_ANONYMOUS_FILES
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            await _read(reader, repository, sha, paths[:limit], results)
    except TimeoutError:
        pass
    return results


__all__ = ["github_file_history", "read_github_histories"]
