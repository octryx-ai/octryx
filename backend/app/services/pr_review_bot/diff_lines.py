"""Which lines of a pull request a review comment may anchor on, read from its unified diff."""

from __future__ import annotations

from dataclasses import dataclass, field

from octryx_code_intelligence import read_diff
from octryx_code_intelligence.diffs import DiffFile

ADDED, CONTEXT = "ADDED", "CONTEXT"


@dataclass(slots=True)
class FileChange:
    path: str
    added: int = 0
    removed: int = 0
    status: str = "modified"  # added | deleted | renamed | copied | modified | binary
    old_path: str = ""
    lines: dict[int, str] = field(default_factory=dict)  # new-side line → ADDED | CONTEXT
    old_lines: dict[int, int] = field(default_factory=dict)  # a CONTEXT line's new-side number → its old-side one
    text: dict[int, str] = field(default_factory=dict)  # new-side line → its text (a suggestion's range check)


def parse_diff(diff: str) -> dict[str, FileChange]:
    return {file.path: _file_change(file) for file in read_diff(diff).files if file.path}


def _file_change(file: DiffFile) -> FileChange:
    status = "binary" if file.binary and file.status == "modified" else file.status
    change = FileChange(file.path or "", status=status, old_path=(file.old_path or "") if status == "renamed" else "")
    for line in file.lines:
        if line.new is None:
            change.removed += 1
            continue
        change.text[line.new] = line.text
        if line.old is None:
            change.added += 1
            change.lines[line.new] = ADDED
        else:
            change.lines[line.new] = CONTEXT
            change.old_lines[line.new] = line.old
    return change


def _find(files: dict[str, FileChange], path: str) -> FileChange | None:
    # The exact name first: stripping "./" would also drop the dot of a hidden folder.
    return files.get(path) or files.get(path.strip()) or files.get(path.strip().lstrip("./"))


def line_kind(files: dict[str, FileChange], path: str, line: int) -> str:
    change = _find(files, path)
    return change.lines.get(line, "") if change is not None else ""


def old_line_of(files: dict[str, FileChange], path: str, line: int) -> int:
    change = _find(files, path)
    return change.old_lines.get(line, 0) if change is not None else 0


def line_text(files: dict[str, FileChange], path: str, line: int) -> str | None:
    change = _find(files, path)
    return change.text.get(line) if change is not None else None


def range_in_diff(files: dict[str, FileChange], path: str, start: int, end: int) -> bool:
    return start <= end and all(line_kind(files, path, number) for number in range(start, end + 1))


__all__ = ["ADDED", "CONTEXT", "FileChange", "line_kind", "line_text", "old_line_of", "parse_diff", "range_in_diff"]
