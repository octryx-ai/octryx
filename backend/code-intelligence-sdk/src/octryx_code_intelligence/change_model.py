"""Records shared by diff parsing, side selection and graph matching."""

from __future__ import annotations

from dataclasses import dataclass, field

# Inclusive line range. In a diff, ``last == first - 1`` marks the gap before ``first``.
Span = tuple[int, int]


@dataclass(slots=True)
class Notes:
    max_warnings: int
    warnings: list[str] = field(default_factory=list)
    truncated: bool = False

    def warn(self, message: str) -> None:
        if message in self.warnings or len(self.warnings) > self.max_warnings:
            return
        if len(self.warnings) == self.max_warnings:
            message = "Further warnings omitted."
            self.truncated = True
        self.warnings.append(message)

    def truncate(self, message: str) -> None:
        self.truncated = True
        self.warn(message)


@dataclass(slots=True)
class HunkBody:
    old_start: int
    new_start: int
    heading: str
    body: list[str]


@dataclass(slots=True)
class FileChange:
    old_path: str | None = None
    new_path: str | None = None
    git: bool = False
    paired: bool = False
    added: bool = False
    deleted: bool = False
    renamed: bool = False
    copied: bool = False
    binary: bool = False
    mode_changed: bool = False
    combined: bool = False
    incomplete: bool = False
    old_spans: list[Span] = field(default_factory=list)
    new_spans: list[Span] = field(default_factory=list)
    hunks: list[HunkBody] = field(default_factory=list)


@dataclass(slots=True)
class PathChange:
    spans: list[Span] = field(default_factory=list)
    sections: int = 0
    whole_file: bool = False
    file_level: bool = False
