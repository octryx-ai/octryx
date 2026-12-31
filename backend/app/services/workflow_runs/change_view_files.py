"""The changed files of a change view: one shape for both sources, then bounded and redacted for a reader."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from octryx_code_intelligence import read_diff
from octryx_code_intelligence.diffs import DiffFile, DiffHunk

from ...stored_masking import rules
from ..knowledge.sources.repository_snapshot.classification import sensitive_path
from .change_view_redaction import redacted_hunk, redacted_label

MAX_FILES = 300  # listed per checkout
MAX_VIEW_LINES = 10_000  # shown in one view, over all its checkouts
MAX_FILE_LINES = 1_000
MAX_LINE_CHARS = 500
MAX_SOURCE_LINE_CHARS = 4_000  # a longer line (minified code) is not shown at all
MAX_PATH_CHARS = 1_000
REDACTION_LOOKAHEAD = 200

WITHHELD_BINARY = "binary"
WITHHELD_LIMIT = "view_limit"
WITHHELD_SENSITIVE = "sensitive_path"
WITHHELD_SPECIAL = "special_file"
WITHHELD_TOO_LARGE = "too_large"
WITHHELD_UNREADABLE = "unreadable"
WITHHELD_UNSAFE = "unsafe_path"

_DRIVE = re.compile(r"[A-Za-z]:")


@dataclass(frozen=True, slots=True)
class ChangedFile:
    old_path: str | None
    new_path: str | None
    status: str
    additions: int | None = None
    deletions: int | None = None
    hunks: tuple[DiffHunk, ...] = ()
    withheld: str | None = None

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(path for path in (self.old_path, self.new_path) if path is not None))


@dataclass(slots=True)
class LineBudget:
    left: int = MAX_VIEW_LINES


def safe_path(path: str) -> bool:
    # U+FFFD: a name that is not UTF-8 no longer names the file it came from.
    return (0 < len(path) <= MAX_PATH_CHARS and path.isprintable() and "\ufffd" not in path and "\\" not in path
            and not _DRIVE.match(path) and all(part not in ("", ".", "..") for part in path.split("/")))


def path_refusal(paths: tuple[str, ...]) -> str | None:
    if not paths or not all(map(safe_path, paths)):
        return WITHHELD_UNSAFE
    credential_file = rules().credential_file
    return WITHHELD_SENSITIVE if any(sensitive_path(path) or credential_file(path) for path in paths) else None


def from_diff(file: DiffFile) -> ChangedFile:
    withheld = path_refusal(file.paths) or (
        WITHHELD_BINARY if file.binary else None if file.complete else WITHHELD_UNREADABLE)
    kinds = [line.kind for line in file.lines] if file.complete else None
    return ChangedFile(file.old_path, file.new_path, file.status,
                       kinds.count("added") if kinds is not None else None,
                       kinds.count("removed") if kinds is not None else None,
                       () if withheld else file.hunks, withheld)


def files_of_patch(patch: str) -> list[ChangedFile] | None:
    # None: a changed path may be missing, so the patch is no whole change.
    diff = read_diff(patch)
    return [from_diff(file) for file in diff.files] if diff.complete else None


def _hunk_view(hunk: DiffHunk, file: ChangedFile, limit: int) -> tuple[dict[str, Any], int]:
    lines = list(hunk.lines)
    long = [len(line.text) > MAX_SOURCE_LINE_CHARS for line in lines]
    # Redacted before it is cut, with lines beyond the cut, so a cut never hides the marker that names a secret.
    read = [replace(line, text="") if too_long else line
            for line, too_long in list(zip(lines, long, strict=True))[:limit + REDACTION_LOOKAHEAD]]
    heading, texts = redacted_hunk(hunk.heading[:MAX_SOURCE_LINE_CHARS], read,
                                   old_path=file.old_path, new_path=file.new_path)
    shown = [{"kind": line.kind, "old": line.old, "new": line.new, "text": text[:MAX_LINE_CHARS],
              "truncated": too_long or len(text) > MAX_LINE_CHARS}
             for line, text, too_long in list(zip(read, texts, long, strict=False))[:limit]]
    return {"old_start": hunk.old_start, "new_start": hunk.new_start,
            "heading": heading[:MAX_LINE_CHARS],
            "lines": shown, "truncated": len(shown) < len(lines)}, len(shown)


def _label(path: str | None) -> str | None:
    return redacted_label(path) if path is not None and safe_path(path) else None


def file_view(file: ChangedFile, budget: LineBudget) -> dict[str, Any]:
    withheld, hunks, truncated = file.withheld, [], False
    if withheld is None:
        allowed = min(MAX_FILE_LINES, budget.left)
        for hunk in file.hunks:
            if allowed <= 0:
                truncated = True
                break
            view, used = _hunk_view(hunk, file, allowed)
            hunks.append(view)
            allowed -= used
            budget.left -= used
            truncated = truncated or view["truncated"]
        if file.hunks and not hunks:
            withheld = WITHHELD_LIMIT
    return {"old_path": _label(file.old_path), "new_path": _label(file.new_path), "status": file.status,
            "additions": file.additions, "deletions": file.deletions, "withheld": withheld, "hunks": hunks,
            "truncated": truncated}


def files_view(files: tuple[ChangedFile, ...], budget: LineBudget) -> dict[str, Any]:
    return {"files": [file_view(file, budget) for file in files[:MAX_FILES]], "total_files": len(files),
            "files_truncated": len(files) > MAX_FILES}


__all__ = ["MAX_FILES", "MAX_VIEW_LINES", "WITHHELD_BINARY", "WITHHELD_LIMIT", "WITHHELD_SENSITIVE",
           "WITHHELD_SPECIAL", "WITHHELD_TOO_LARGE", "WITHHELD_UNREADABLE", "WITHHELD_UNSAFE", "ChangedFile",
           "LineBudget", "files_of_patch", "files_view", "path_refusal", "safe_path"]
