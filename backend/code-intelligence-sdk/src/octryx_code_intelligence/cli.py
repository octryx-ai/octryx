"""Command line impact analysis for a trusted local git repository or an exported snapshot.

Git is used only to read committed objects: no checkout, hooks, filters, external diff,
textconv or network. Input that exceeds a bound is rejected; files that cannot be
analyzed are counted in ``input.skipped`` and turn a ``ready`` result into ``partial``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections import Counter
from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Any

from .cli_arguments import parse_args
from .formats import DEFAULT_NAMES, DEFAULT_SUFFIXES
from .git_objects import GIT_TIMEOUT_SECONDS, MAX_PATH_CHARS, InputError, resolve_commit, run_git
from .history import history_anchors
from .report import format_report
from .resources import MAX_SQL_CHARS
from .snapshot import Snapshot

MAX_FILES = 20_000
MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 128_000_000
MAX_LISTING_BYTES = 64_000_000
MAX_DIFF_BYTES = 10_000_000
MAX_SNAPSHOT_BYTES = 256_000_000
_BATCH_HEADER_BYTES = 128

# --- Git input ---


def _selected(path: str, include: Sequence[str]) -> bool:
    # Environment files are left out by default: they usually hold credentials.
    if include:
        return any(fnmatchcase(path, pattern) for pattern in include)
    name = PurePosixPath(path)
    return name.suffix.lower() in DEFAULT_SUFFIXES or any(fnmatchcase(name.name, item) for item in DEFAULT_NAMES)


def _select_blobs(repo: Path, commit: str, include: Sequence[str], skipped: Counter[str]) -> list[tuple[str, str, int]]:
    """Return ``(path, object id, size)`` of the files to index."""
    listing = run_git(repo, "ls-tree", "-r", "-l", "-z", "--full-tree", commit, limit=MAX_LISTING_BYTES)
    blobs: list[tuple[str, str, int]] = []
    total = 0
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        metadata, _, raw_path = entry.partition(b"\t")
        mode, kind, object_id, size_text = metadata.decode("ascii").split()
        path = raw_path.decode("utf-8", "replace")
        if kind == "commit":
            # Without --include a submodule is always missing code.
            if not include or _selected(path, include):
                skipped["submodule"] += 1
            continue
        if not _selected(path, include):
            continue
        size = int(size_text)
        if mode == "120000":
            skipped["symlink"] += 1
        elif path.encode() != raw_path or len(path) > MAX_PATH_CHARS or re.search(r"[\x00-\x1f\\]", path):
            skipped["unsupported_path"] += 1
        elif size > (MAX_SQL_CHARS if path.lower().endswith(".sql") else MAX_FILE_BYTES):
            skipped["too_large"] += 1
        else:
            blobs.append((path, object_id, size))
            total += size
            if len(blobs) > MAX_FILES or total > MAX_TOTAL_BYTES:
                raise InputError(
                    f"source exceeds {MAX_FILES} files or {MAX_TOTAL_BYTES} bytes; narrow it with --include"
                )
    return blobs


def _read_blobs(repo: Path, blobs: Sequence[tuple[str, str, int]], skipped: Counter[str]) -> dict[str, str]:
    files: dict[str, str] = {}
    limit = sum(size + _BATCH_HEADER_BYTES for _, _, size in blobs)
    # A file, not a pipe: git may fill its output before it has read every request.
    with tempfile.TemporaryFile() as requests:
        requests.write(b"".join(object_id.encode() + b"\n" for _, object_id, _ in blobs))
        requests.seek(0)
        output = run_git(repo, "cat-file", "--batch", limit=limit, stdin=requests)
    offset = 0
    for path, object_id, size in blobs:
        header = f"{object_id} blob {size}\n".encode()
        start = offset + len(header)
        offset = start + size + 1
        if output[start - len(header) : start] != header or output[offset - 1 : offset] != b"\n":
            raise InputError("git cat-file returned incomplete objects")
        try:
            text = output[start : start + size].decode("utf-8-sig")
        except UnicodeDecodeError:
            text = "\0"
        if "\0" in text:
            skipped["not_utf8_text"] += 1
        else:
            files[path] = text
    return files


def _read_diff(repo: Path, base: str, head: str, include: Sequence[str] = ()) -> str:
    # Plumbing ignores the user-interface diff settings, so the format is stable.
    output = run_git(
        repo, "diff-tree", "-r", "-p", "-M", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
        "--src-prefix=a/", "--dst-prefix=b/", base, head, "--", *(":(top)"+pattern for pattern in include),
        limit=MAX_DIFF_BYTES,
    )  # fmt: skip
    return output.decode("utf-8", "replace")


# --- Snapshot input and output ---


def _index(repo: Path, commit: str, include: Sequence[str], summary: dict[str, Any]) -> Snapshot:
    skipped: Counter[str] = Counter()
    blobs = _select_blobs(repo, commit, include, skipped)
    files = _read_blobs(repo, blobs, skipped) if blobs else {}
    if not files:
        raise InputError("no readable source files matched")
    summary.update(files=len(files), include=list(include), skipped=dict(sorted(skipped.items())))
    return Snapshot.from_files(repo.name or "repository", commit, files)


def _load_snapshot(path: Path) -> Snapshot:
    with path.open("rb") as stream:
        raw = stream.read(MAX_SNAPSHOT_BYTES + 1)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise InputError(f"snapshot exceeds {MAX_SNAPSHOT_BYTES} bytes")
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise TypeError
        return Snapshot.from_dict(data)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
        raise InputError("snapshot file is not a valid snapshot") from error


def _run(args: argparse.Namespace) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    repo = Path(args.repo).resolve() if args.repo is not None else None
    commit = head = ""
    if repo is not None:
        commit = summary["revision"] = resolve_commit(repo, "HEAD" if args.revision is None else args.revision)
        if args.compare is not None:
            head = summary["compare"] = resolve_commit(repo, args.compare)

    if args.snapshot is not None:
        snapshot = _load_snapshot(Path(args.snapshot))
    else:
        assert repo is not None
        snapshot = _index(repo, head if args.side == "head" else commit, args.include, summary)
    skipped = summary.get("skipped")
    if args.export is not None and skipped:
        reasons = ", ".join(f"{reason}: {count}" for reason, count in skipped.items())
        raise InputError(f"refusing to export an incomplete snapshot ({reasons}); narrow it with --include")

    bounds = {"depth": args.depth, "max_nodes": args.max_nodes}
    if args.compare is not None:
        assert repo is not None
        diff = _read_diff(repo, commit, head, args.include)
        result = dict(
            snapshot.changes(diff, side=args.side, expected_revision=head if args.side == "head" else commit, **bounds)
        )
    elif args.export is not None and args.symbol is args.path is args.node_id is None:
        result = {"status": "ready"}
    else:
        result = dict(snapshot.impact(args.symbol, node_id=args.node_id, path=args.path, **bounds))
    if args.history and repo is not None and result.get("seed_ids"):
        nodes = {n["id"]: n for n in result["nodes"]}
        result["history"] = {}
        for key in result["seed_ids"][:3]:
            row = nodes[key]
            selected = {"path": row["path"]} if row["node_type"] == "file" else row
            result["history"][key] = history_anchors(repo, result["revision"], selected)
        if len(result["seed_ids"]) > 3:
            result["limits_reached"].append("history_seed_limit")
            result["truncated"] = True
            result["status"] = "truncated"
    if args.include:
        result.setdefault("warnings", []).append("Index limited by --include; other dependents may be missing")
        result["warning_count"] = result.get("warning_count", 0) + 1
    if (skipped or args.include) and result.get("status") == "ready":
        result["status"] = "partial"
    result["input"] = summary

    if args.export is not None:
        data = snapshot.as_dict()
        if args.include:
            data.setdefault("warnings", []).append(result["warnings"][-1])
        warnings = data.get("warnings", [])
        if warnings and "seed_ids" not in result and result["status"] in {"ready", "partial"}:
            result.update(status="partial", warnings=warnings[:100], warning_count=len(warnings))
        text = json.dumps(data, sort_keys=True)
        if len(text) + 1 > MAX_SNAPSHOT_BYTES:
            raise InputError(f"snapshot exceeds {MAX_SNAPSHOT_BYTES} bytes; narrow it with --include")
        # Exclusive creation never overwrites a file or follows a planted link.
        with open(args.export, "x", encoding="utf-8") as stream:
            stream.write(text + "\n")
        result["export"] = args.export
    return result


# --- Command line ---


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = _run(args)
    except OSError as error:
        result = {"status": "error", "error": error.strerror or "file access failed"}
    except ValueError as error:
        result = {"status": "error", "error": str(error)}
    print(format_report(result) if args.format == "text" else json.dumps(result, indent=2, sort_keys=True))
    if result["status"] == "error":
        return 2
    return 0 if result["status"] in ("ready", "partial", "truncated") else 1


__all__ = ["GIT_TIMEOUT_SECONDS", "InputError", "main"]


if __name__ == "__main__":
    sys.exit(main())
