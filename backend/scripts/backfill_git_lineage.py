"""Add first-parent lineage to an existing snapshot history file, from a trusted local Git checkout.

    python scripts/backfill_git_lineage.py --repo CHECKOUT --history history-<commit>.json
    python scripts/backfill_git_lineage.py --repo CHECKOUT --history history-<commit>.json --output NEW.json

Without ``--output`` nothing is written. The report on stdout holds counts only, no paths or references.
The checkout's HEAD must be the commit of the history file. Only files already recorded there get lineage, and
only when their digest matches the committed bytes. The checkout is read with bounded, read-only Git commands.
The result holds commit ids, dates, issue references and fixed check codes, never messages, identities or
content. The output must be a new file outside the checkout; moving it into place is the operator's step.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from octryx_code_intelligence.git_objects import COMMIT_ID, InputError, resolve_commit, run_git
from octryx_code_intelligence.history import issue_references
from octryx_code_intelligence.lineage import (
    MAX_CONTENT_BYTES,
    HistoricalChange,
    HistoricalCommit,
    LineageSelection,
    check_codes,
    first_parent_chain,
    historical_pins,
    lineage_references,
    lineage_row,
    needs_content,
)

DEFAULT_DEPTH = 500
MAX_DEPTH = 5_000
MAX_HISTORY_BYTES = 16_000_000  # the reader of these files accepts no more
MAX_FILE_BYTES = 8_000_000
MAX_GIT_BYTES = 64_000_000
BLOB_BATCH_BYTES = 32_000_000
_BLOB_BATCH_COUNT = 1_000
_BLOB_HEADER_BYTES = 200
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _log(repo: Path, *selection: str) -> list[HistoricalCommit]:
    output = run_git(
        repo, "log", "-z", "-s", "--format=%H%x00%cs%x00%P%x00%B", "--encoding=UTF-8", "--no-color",
        "--no-show-signature", "--no-ext-diff", "--no-textconv", *selection, "--", limit=MAX_GIT_BYTES,
    )  # fmt: skip
    fields = output.decode("utf-8", "replace").split("\0")
    if fields.pop() or len(fields) % 4:
        raise InputError("unexpected git log output")
    commits = []
    for index in range(0, len(fields), 4):
        commit, date, parent_ids, message = fields[index : index + 4]
        parents = tuple(parent_ids.split())
        if not all(COMMIT_ID.fullmatch(value) for value in (commit, *parents)) or not _DATE.fullmatch(date):
            raise InputError("unexpected git log output")
        commits.append(HistoricalCommit(commit, parents, date, tuple(issue_references(message))))
    return commits


def _read_commits(repo: Path, head: str, depth: int) -> dict[str, HistoricalCommit]:
    """The first-parent chain plus the commits it merged, which only add their issue references."""
    commits = {commit.id: commit for commit in _log(repo, "--first-parent", f"--max-count={depth}", head)}
    merged = [parent for commit in commits.values() for parent in commit.parents[1:]]
    merged = [parent for parent in dict.fromkeys(merged) if parent not in commits]
    for index in range(0, len(merged), 200):
        for commit in _log(repo, "--no-walk", *merged[index : index + 200]):
            commits.setdefault(commit.id, commit)
    return commits


def _changes(repo: Path, commit: HistoricalCommit) -> Iterator[HistoricalChange]:
    output = run_git(
        repo, "diff-tree", "-r", "-z", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff", "--no-textconv",
        commit.parents[0], commit.id, "--", limit=MAX_GIT_BYTES,
    )  # fmt: skip
    fields = output.split(b"\0")
    if fields.pop() or len(fields) % 2:
        raise InputError("unexpected git diff-tree output")
    for index in range(0, len(fields), 2):
        _, mode, _, blob, status = fields[index].decode("ascii").split(" ")
        if mode == "160000":  # a submodule
            continue
        deleted = status == "D"
        path = fields[index + 1].decode("utf-8", "surrogateescape")
        yield HistoricalChange(commit, path, None if deleted else blob, deleted)


def _head_blobs(repo: Path, head: str) -> dict[str, str]:
    output = run_git(repo, "ls-tree", "-r", "-z", "--full-tree", head, limit=MAX_GIT_BYTES)
    blobs = {}
    for entry in output.split(b"\0")[:-1]:
        details, _, path = entry.partition(b"\t")
        mode, _, blob = details.decode("ascii").split(" ")
        if mode in ("100644", "100755"):
            blobs[path.decode("utf-8", "surrogateescape")] = blob
    return blobs


def _cat_file(repo: Path, option: str, blobs: Sequence[str], limit: int) -> bytes:
    with tempfile.TemporaryFile() as requests:
        requests.write("".join(f"{blob}\n" for blob in blobs).encode("ascii"))
        requests.seek(0)
        return run_git(repo, "cat-file", option, limit=limit, stdin=requests)


def _read_blobs(repo: Path, blobs: Iterable[str], max_bytes: int) -> Iterator[tuple[str, bytes]]:
    """Yield the readable blobs of at most ``max_bytes`` each, holding one bounded batch in memory."""
    wanted = list(dict.fromkeys(blobs))
    batch: list[str] = []
    total = 0
    for index in range(0, len(wanted), _BLOB_BATCH_COUNT):
        chunk = wanted[index : index + _BLOB_BATCH_COUNT]
        listing = _cat_file(repo, "--batch-check", chunk, len(chunk) * _BLOB_HEADER_BYTES).decode("ascii")
        for line in listing.splitlines():
            blob, _, rest = line.partition(" ")
            kind, _, size = rest.partition(" ")
            if kind != "blob" or int(size) > max_bytes:
                continue
            if batch and total + int(size) > BLOB_BATCH_BYTES:
                yield from _contents(repo, batch, total)
                batch, total = [], 0
            batch.append(blob)
            total += int(size)
        if batch:
            yield from _contents(repo, batch, total)
            batch, total = [], 0


def _contents(repo: Path, blobs: Sequence[str], total: int) -> Iterator[tuple[str, bytes]]:
    output = _cat_file(repo, "--batch", blobs, total + len(blobs) * _BLOB_HEADER_BYTES)
    position = 0
    for expected in blobs:
        end = output.index(b"\n", position)
        blob, kind, size = output[position:end].decode("ascii").split(" ")
        if blob != expected or kind != "blob":
            raise InputError("unexpected git cat-file output")
        position = end + 1 + int(size)
        yield blob, output[end + 1 : position]
        position += 1


def _matching_files(repo: Path, head_blobs: dict[str, str], files: dict[str, Any]) -> set[str]:
    """The recorded files whose digest is the one of the committed bytes."""
    by_blob: dict[str, list[str]] = {}
    for path in files:
        if path in head_blobs:
            by_blob.setdefault(head_blobs[path], []).append(path)
    matching = set()
    for blob, data in _read_blobs(repo, by_blob, MAX_FILE_BYTES):
        digest = hashlib.sha256(data).hexdigest()
        matching.update(path for path in by_blob[blob] if files[path]["digest"] == digest)
    return matching


def add_lineage(repo: Path, index: dict[str, Any], *, depth: int = DEFAULT_DEPTH) -> dict[str, Any]:
    """Set ``lineage`` on the matching records of ``index`` and return a report of counts."""
    revision, files = index["revision"], index["files"]
    if not isinstance(revision, str) or not COMMIT_ID.fullmatch(revision):
        raise InputError("history file has no full commit id")
    if resolve_commit(repo, "HEAD") != revision:
        raise InputError("HEAD of the checkout is not the commit of the history file")
    head_blobs = _head_blobs(repo, revision)
    matching = _matching_files(repo, head_blobs, files)
    commits = _read_commits(repo, revision, depth)
    chain, complete = first_parent_chain(commits, revision, depth)
    shallow = run_git(repo, "rev-parse", "--is-shallow-repository", limit=100).strip() != b"false"

    selection = LineageSelection(matching)
    unreadable = 0
    for commit in chain:
        if commit.parents:
            try:
                selection.add(_changes(repo, commit))
            except InputError:
                unreadable += 1
    complete = complete and not shallow and not unreadable and not selection.limited

    classified: dict[str, set[str]] = {}
    for path, changes in selection.changes.items():
        for change in changes:
            if change.blob and needs_content(path):
                classified.setdefault(change.blob, set()).add(path)
    checks = {
        (path, blob): (check_codes(path, data), historical_pins(path, data))
        for blob, data in _read_blobs(repo, classified, MAX_CONTENT_BYTES)
        for path in classified[blob]
    }

    codes: Counter[str] = Counter()
    rows = same = 0
    for path, record in files.items():
        lineage = []
        for change in selection.changes.get(path, ()):
            row = lineage_row(
                change,
                lineage_references(change.commit, commits),
                same_content=change.blob == head_blobs[path],
                checks=checks.get((path, change.blob), (check_codes(path), []))[0],
            )
            if pins := checks.get((path, change.blob), ([], []))[1]:
                row["pins"] = pins
            lineage.append(row)
            codes.update(row["checks"])
            same += row["same_content"]
        rows += len(lineage)
        record["history"]["lineage"] = lineage
        record["history"]["lineage_complete"] = complete and path in matching
    return {
        "revision": revision,
        "files": len(files),
        "files_matching": len(matching),
        "files_with_lineage": len(selection.changes),
        "commits_examined": len(chain),
        "commits_unreadable": unreadable,
        "rows": rows,
        "rows_same_content": same,
        "checks": dict(sorted(codes.items())),
        "complete": complete,
    }


def _load(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        raw = handle.read(MAX_HISTORY_BYTES + 1)
    if len(raw) > MAX_HISTORY_BYTES:
        raise InputError("history file is too large")
    try:
        index = json.loads(raw)
        valid = isinstance(index["revision"], str) and all(
            isinstance(record["digest"], str) and isinstance(record["history"], dict)
            for record in index["files"].values()
        )
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        valid = False
    if not valid:
        raise InputError("history file has an unexpected format")
    return index


def _check_output(repo: Path, output: Path) -> None:
    folders = run_git(repo, "rev-parse", "--show-toplevel", "--absolute-git-dir", "--git-common-dir", limit=20_000)
    target = output.resolve()
    if any(target.is_relative_to((repo / line).resolve()) for line in folders.decode().splitlines()):
        raise InputError("output must be outside the checkout")
    if output.exists() or output.is_symlink():
        raise InputError("output already exists")


def _write(output: Path, index: dict[str, Any]) -> None:
    data = json.dumps(index).encode()
    if len(data) > MAX_HISTORY_BYTES:
        raise InputError("result is too large for the history reader; nothing was written")
    with output.open("xb") as handle:
        handle.write(data)


def _depth(value: str) -> int:
    depth = int(value)
    if not 1 <= depth <= MAX_DEPTH:
        raise argparse.ArgumentTypeError(f"must be from 1 to {MAX_DEPTH}")
    return depth


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add first-parent lineage to a snapshot history file.")
    parser.add_argument("--repo", type=Path, required=True, help="trusted local checkout at the recorded commit")
    parser.add_argument("--history", type=Path, required=True, help="existing history-<commit>.json")
    parser.add_argument("--output", type=Path, help="new file outside the checkout; omit to only report")
    parser.add_argument("--depth", type=_depth, default=DEFAULT_DEPTH, help="first-parent commits to examine")
    options = parser.parse_args(argv)
    try:
        repo = options.repo.resolve()
        if options.output:
            _check_output(repo, options.output)
        index = _load(options.history)
        report = add_lineage(repo, index, depth=options.depth)
        if options.output:
            _write(options.output, index)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"error: {type(error).__name__}", file=sys.stderr)
        return 2
    print(json.dumps({**report, "written": bool(options.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
