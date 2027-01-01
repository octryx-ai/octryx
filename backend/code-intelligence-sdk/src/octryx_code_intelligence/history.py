"""Commit anchors for a graph node, read from a trusted local git repository.

Callers authorize the repository. Results hold only commit ids, dates and issue references;
messages, code, paths and identities are never returned, and failures become fixed warnings.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple

from .git_objects import COMMIT_ID, MAX_PATH_CHARS, resolve_commit, run_git
from .ticket_references import MAX_REFERENCES, issue_references

__all__ = ["MAX_REFERENCES", "history_anchors", "issue_references"]

MAX_COMMITS = 50
MAX_OUTPUT_BYTES = 4_000_000
_MAX_LINE = 10_000_000

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class _Commit(NamedTuple):
    id: str
    date: str
    has_parents: bool
    references: list[str]


def _log(repo: Path, commit: str, count: int, *selection: str) -> list[_Commit]:
    # The explicit options override repository configuration that changes the output or runs gpg.
    output = run_git(
        repo, "log", "-z", "-s", f"--max-count={count}", "--format=%H%x00%cs%x00%P%x00%B", "--encoding=UTF-8",
        "--no-color", "--no-show-signature", "--no-follow", "--no-ext-diff", "--no-textconv", commit, *selection,
        limit=MAX_OUTPUT_BYTES,
    )  # fmt: skip
    fields = output.decode("utf-8", "replace").split("\0")
    if fields.pop() or len(fields) % 4:
        raise ValueError("unexpected git log output")
    commits = []
    for index in range(0, len(fields), 4):
        commit_id, date, parents, message = fields[index : index + 4]
        if not COMMIT_ID.fullmatch(commit_id) or not _DATE.fullmatch(date):
            raise ValueError("unexpected git log output")
        commits.append(_Commit(commit_id, date, bool(parents), issue_references(message)))
    return commits


def _definition(repo: Path, commit: str, path: str, line: int) -> _Commit:
    # Incremental output leaves out the source line itself.
    output = run_git(
        repo, "blame", "--incremental", "--no-textconv", "--ignore-revs-file=", "-L", f"{line},{line}",
        commit, "--", path, limit=MAX_OUTPUT_BYTES,
    )  # fmt: skip
    commit_id = output.split(b" ", 1)[0].decode("ascii", "replace")
    if not COMMIT_ID.fullmatch(commit_id):
        raise ValueError("unexpected git blame output")
    return _log(repo, commit_id, 1, "--no-walk")[0]


def _is_cut(repo: Path, commit: _Commit) -> bool:
    """Whether a shallow clone hides the parents, so the commit seems to add every file."""
    if commit.has_parents:
        return False
    raw = run_git(repo, "cat-file", "commit", commit.id, limit=MAX_OUTPUT_BYTES)
    return any(line.startswith(b"parent ") for line in raw.partition(b"\n\n")[0].split(b"\n"))


def _valid_path(path: object) -> bool:
    return (
        isinstance(path, str)
        and len(path) <= MAX_PATH_CHARS
        and not re.search(r"[\x00-\x1f\\]", path)
        and all(part not in ("", ".", "..") for part in path.split("/"))
    )


def history_anchors(repo: Path, revision: str, node: Mapping[str, Any], *, limit: int = 5) -> dict[str, Any]:
    """Return up to ``limit`` commits behind ``node`` as of ``revision``, a full commit id.

    The commit that last changed ``line_start`` comes first, then the newest commits of the
    file under its current path. Commits at the cut of a shallow clone are omitted because
    git cannot tell what they changed. Unusable input gives no commits and a warning.
    """
    commits: list[dict[str, Any]] = []
    warnings: list[str] = []
    result = {"commits": commits, "warnings": warnings}

    if type(limit) is not int or not 1 <= limit <= MAX_COMMITS:
        warnings.append(f"limit must be an integer from 1 to {MAX_COMMITS}")
    if not isinstance(revision, str) or not COMMIT_ID.fullmatch(revision):
        warnings.append("revision must be a full commit id")
    elif node.get("revision", revision) != revision:
        warnings.append("node belongs to another revision")
    path, line = node.get("path"), node.get("line_start")
    if not _valid_path(path):
        warnings.append("node has no valid repository-relative path")
    if line is not None and (type(line) is not int or not 1 <= line <= _MAX_LINE):
        warnings.append("node has an invalid line_start")
    if warnings:
        return result

    try:
        if resolve_commit(repo, revision) != revision:
            raise ValueError("not a commit id")
        state = run_git(repo, "rev-parse", "--is-shallow-repository", "--show-cdup", limit=10_000).decode().split("\n")
    except (OSError, ValueError):
        warnings.append("revision is not available in the repository")
        return result
    shallow = state[0] != "false"
    # Blame takes paths relative to the working directory, which may be below the top level.
    to_top = state[1] if re.fullmatch(r"(?:\.\./)+", state[1]) else ""
    if shallow:
        warnings.append("repository history is shallow; older commits are missing and commits at the cut are omitted")
    try:
        if run_git(repo, "cat-file", "-t", f"{revision}:{path}", limit=100).strip() != b"blob":
            raise ValueError("not a file")
    except (OSError, ValueError):
        warnings.append("file is not available at the revision")
        return result

    found: dict[str, tuple[_Commit, str]] = {}
    if line is not None:
        try:
            definition = _definition(repo, revision, to_top + path, line)
            if not (shallow and _is_cut(repo, definition)):
                found[definition.id] = (definition, "definition_line")
        except (OSError, ValueError):
            warnings.append("definition line history is unavailable")
    try:
        for commit in _log(repo, revision, limit, "--", f":(top,literal){path}"):
            if commit.id not in found and not (shallow and _is_cut(repo, commit)):
                found[commit.id] = (commit, "file_history")
    except (OSError, ValueError):
        warnings.append("file history is unavailable")

    for commit, basis in list(found.values())[:limit]:
        commits.append({"commit": commit.id, "date": commit.date, "references": commit.references, "basis": basis})
    return result
