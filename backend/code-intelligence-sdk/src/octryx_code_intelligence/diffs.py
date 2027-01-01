"""Read the changed paths and numbered lines of a unified diff."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from .change_model import FileChange, HunkBody, Notes
from .diff_parsing import parse_diff

LineKind = Literal["added", "removed", "context"]
Status = Literal["added", "deleted", "renamed", "copied", "modified"]
_KINDS: dict[str, LineKind] = {"+": "added", "-": "removed"}


@dataclass(frozen=True, slots=True)
class DiffLine:
    """One line without its line ending; ``old`` or ``new`` is None on the side it is absent from."""

    kind: LineKind
    old: int | None
    new: int | None
    text: str


@dataclass(frozen=True, slots=True)
class DiffHunk:
    old_start: int
    new_start: int
    heading: str
    body: tuple[str, ...]

    @property
    def lines(self) -> Iterator[DiffLine]:
        old, new = self.old_start, self.new_start
        for raw in self.body:
            if raw.startswith("\\"):
                continue
            kind = _KINDS.get(raw[:1], "context")
            text = raw[1:].removesuffix("\r")
            yield DiffLine(kind, None if kind == "added" else old, None if kind == "removed" else new, text)
            old += kind != "added"
            new += kind != "removed"


@dataclass(frozen=True, slots=True)
class DiffFile:
    """One changed file; ``complete`` is False when some of its lines could not be read."""

    old_path: str | None
    new_path: str | None
    status: Status
    binary: bool
    complete: bool
    hunks: tuple[DiffHunk, ...]

    @property
    def path(self) -> str | None:
        return self.new_path if self.new_path is not None else self.old_path

    @property
    def paths(self) -> tuple[str, ...]:
        """The old and new path; both differ for a rename or copy."""
        return tuple(dict.fromkeys(path for path in (self.old_path, self.new_path) if path is not None))

    @property
    def lines(self) -> Iterator[DiffLine]:
        for hunk in self.hunks:
            yield from hunk.lines


@dataclass(frozen=True, slots=True)
class Diff:
    """The files of a diff; ``complete`` is False when a changed path may be missing from them."""

    files: tuple[DiffFile, ...]
    complete: bool

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(path for file in self.files for path in file.paths))


def read_diff(diff: str) -> Diff:
    """Read every file of ``diff``. Check ``complete`` before concluding that a path did not change."""
    notes = Notes(max_warnings=1)
    changes = parse_diff(diff, notes, max_files=len(diff) + 1)
    recognized = bool(changes) or not diff.strip()
    return Diff(tuple(map(_file, changes)), recognized and not notes.warnings and all(map(_paths_known, changes)))


def _paths_known(change: FileChange) -> bool:
    # Without git headers a hunk with a wrong length can swallow the next file's header.
    return change.old_path is not None and change.new_path is not None and (change.git or not change.incomplete)


def _file(change: FileChange) -> DiffFile:
    return DiffFile(
        old_path=None if change.added else change.old_path,
        new_path=None if change.deleted else change.new_path,
        status=_status(change),
        binary=change.binary,
        complete=not (change.incomplete or change.combined or change.binary),
        hunks=tuple(map(_hunk, change.hunks)),
    )


def _status(change: FileChange) -> Status:
    if change.added:
        return "added"
    if change.deleted:
        return "deleted"
    if change.copied:
        return "copied"
    return "renamed" if change.renamed or change.old_path != change.new_path else "modified"


def _hunk(hunk: HunkBody) -> DiffHunk:
    return DiffHunk(hunk.old_start, hunk.new_start, hunk.heading, tuple(hunk.body))


__all__ = ["Diff", "DiffFile", "DiffHunk", "DiffLine", "read_diff"]
