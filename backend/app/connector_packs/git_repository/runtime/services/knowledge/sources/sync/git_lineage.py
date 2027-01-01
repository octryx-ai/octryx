"""Bounded first-parent lineage for files, read through the pinned Data Center tree of ``git_history``."""
# Path-limited commit listings leave out merge commits. This walks the first parents of the pinned commit and
# records which merges and direct commits changed an already known file. Rows never hold messages, identities or
# content. Every failed or skipped read leaves the conservative value in place.

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from urllib.parse import quote

import httpx
from octryx_code_intelligence.history import issue_references
from octryx_code_intelligence.lineage import (
    MAX_CONTENT_BYTES,
    HistoricalChange,
    HistoricalCommit,
    LineageSelection,
    blob_id,
    check_codes,
    first_parent_chain,
    historical_pins,
    lineage_references,
    lineage_row,
    needs_content,
)

from ....connector_auth.oidc_client_credentials import OidcTokenError
from ....outbound_egress import EgressRefusedError
from ....repository_hosts import SHA
from .contract import ConnectorError

MAX_CHAIN = 100
MAX_COMMIT_PAGES = 10
MAX_CHANGE_PAGES = 5
MAX_RAW_READS = 400
TIMEOUT_SECONDS = 120
_PARALLEL = 4
_COMMIT_PAGE = 100  # the server's own default maximum
_CHANGE_PAGE = 500

READ_ERRORS = (
    ConnectorError, EgressRefusedError, OidcTokenError, httpx.HTTPError, TimeoutError,
    ValueError, TypeError, KeyError, OverflowError, AttributeError,
)


def _commit(row) -> HistoricalCommit:
    parents = tuple(parent["id"] for parent in row["parents"])
    if not all(SHA.fullmatch(value) for value in (row["id"], *parents)):
        raise ValueError("invalid commit")
    day = datetime.fromtimestamp(row["committerTimestamp"] / 1000, UTC).date()
    return HistoricalCommit(row["id"], parents, str(day), tuple(issue_references(row.get("message") or "")))


def _file_changes(commit: HistoricalCommit, row) -> list[HistoricalChange]:
    if row.get("nodeType") not in (None, "FILE"):
        return []
    blob = row.get("contentId")
    if not isinstance(blob, str) or not SHA.fullmatch(blob) or not blob.strip("0"):
        blob = None
    deleted = row.get("type") == "DELETE"
    changes = [HistoricalChange(commit, row["path"]["toString"], None if deleted else blob, deleted)]
    if row.get("type") == "MOVE" and row.get("srcPath"):
        changes.append(HistoricalChange(commit, row["srcPath"]["toString"], None, True))
    return changes


def _next_start(page, start: int) -> int | None:
    # The start of the following page, or None after the last one.
    if page["isLastPage"] is True:
        return None
    following = page["nextPageStart"]
    if type(following) is not int or following <= start:
        raise ValueError("invalid page")
    return following


async def _settle(calls) -> list:
    # Run the reads together; an expected read failure becomes None.
    values = await asyncio.gather(*calls, return_exceptions=True)
    for value in values:
        if isinstance(value, BaseException) and not isinstance(value, READ_ERRORS):
            raise value
    return [None if isinstance(value, BaseException) else value for value in values]


class _Lineage:
    # The state collected so far, so a timeout keeps what was already verified.

    def __init__(self, tree, sha: str, paths) -> None:
        self.tree = tree
        self.sha = sha
        self.commits: dict[str, HistoricalCommit] = {}
        self.selection = LineageSelection(paths)
        self.complete = False
        self.verified: dict[tuple[str, str], tuple[bool, list[str], list[str]]] = {}
        self._reads = 0

    async def collect(self) -> None:
        await self._read_commits()
        chain, whole = first_parent_chain(self.commits, self.sha, MAX_CHAIN)
        changed = [commit for commit in chain if commit.parents]  # a root commit has no first parent to compare with
        for index in range(0, len(changed), _PARALLEL):
            for found in await _settle(self._changes(commit) for commit in changed[index : index + _PARALLEL]):
                if found is None:
                    whole = False
                    continue
                changes, last = found
                whole = whole and last
                self.selection.add(changes)
        self.complete = whole and not self.selection.limited
        paths = list(self.selection.changes)
        for index in range(0, len(paths), _PARALLEL):
            await _settle(self._verify(path) for path in paths[index : index + _PARALLEL])

    async def _read_commits(self) -> None:
        start: int | None = 0
        for _ in range(MAX_COMMIT_PAGES):
            try:
                page = await self.tree.metadata(
                    "/commits", until=self.sha, merges="include", start=str(start), limit=str(_COMMIT_PAGE)
                )
                rows = [_commit(row) for row in page["values"]]
                following = _next_start(page, start)
            except READ_ERRORS:
                return  # the chain ends at the last commit that was read
            self.commits.update((row.id, row) for row in rows)
            if following is None or len(first_parent_chain(self.commits, self.sha, MAX_CHAIN)[0]) == MAX_CHAIN:
                return
            start = following

    async def _changes(self, commit: HistoricalCommit) -> tuple[list[HistoricalChange], bool]:
        parent = commit.parents[0]
        changes: list[HistoricalChange] = []
        start = 0
        for _ in range(MAX_CHANGE_PAGES):
            page = await self.tree.metadata(
                "/changes", since=parent, until=commit.id, start=str(start), limit=str(_CHANGE_PAGE)
            )
            if (page.get("fromHash") or parent) != parent or (page.get("toHash") or commit.id) != commit.id:
                raise ValueError("changes of another commit")
            for row in page["values"]:
                changes.extend(_file_changes(commit, row))
            following = _next_start(page, start)
            if following is None:
                return changes, True
            start = following
        return changes, False

    async def _raw(self, path: str, commit: str) -> bytes | None:
        if self._reads >= MAX_RAW_READS:
            return None
        self._reads += 1
        try:
            return await self.tree.get("/raw/" + quote(path, safe="/"), MAX_CONTENT_BYTES, at=commit)
        except READ_ERRORS:
            return None

    async def _verify(self, path: str) -> None:
        changes = [change for change in self.selection.changes[path] if not change.deleted]
        head = await self._raw(path, self.sha) if changes else None
        head_blob = None if head is None else blob_id(head)
        for change in changes:
            if head is not None and change.blob == head_blob:
                content, same = head, True
            else:
                content, same = None, False
                if change.blob is None or needs_content(path):
                    content = await self._raw(path, change.commit.id)
                if content is not None and change.blob not in (None, blob_id(content)):
                    content = None  # not the bytes the change listing names
                if content is not None:
                    same = content == head
            self.verified[path, change.commit.id] = (same, check_codes(path, content), historical_pins(path, content))

    def rows(self, path: str) -> list[dict]:
        rows = []
        for change in self.selection.changes.get(path, ()):
            same, checks, pins = self.verified.get((path, change.commit.id)) or (False, check_codes(path), [])
            references = lineage_references(change.commit, self.commits)
            row = lineage_row(change, references, same_content=same, checks=checks)
            if pins:
                row["pins"] = pins
            rows.append(row)
        return rows


async def attach_lineage(tree, sha: str, histories: dict[str, dict]) -> None:
    # Add ``lineage`` rows, newest first, to each history.
    # ``lineage_complete`` is false when a bound or failed read may hide older or other changes.
    lineage = _Lineage(tree, sha, histories)
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            await lineage.collect()
    except READ_ERRORS:
        pass
    for path, history in histories.items():
        history["lineage"] = lineage.rows(path)
        history["lineage_complete"] = lineage.complete


__all__ = ["READ_ERRORS", "attach_lineage"]
