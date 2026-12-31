"""Resolve a unified git diff to the code graph nodes it touches.

The graph describes one revision. ``side="base"`` matches old paths and old line
numbers (graph indexed before the change); ``side="head"`` matches new ones. Each
changed line seeds its innermost symbol, or the file node when no symbol covers it.
Anything that cannot be located precisely is reported as a warning, never guessed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .change_matching import index_nodes, seed_path
from .change_model import FileChange, Notes, PathChange
from .diff_parsing import parse_diff

MAX_DIFF_CHARS = 10_000_000
MAX_FILES = 5_000
MAX_NODES = 1_000_000
MAX_SEED_NODES = 10_000
MAX_WARNINGS = 100


def resolve_changes(diff: str, nodes: Iterable[Mapping[str, Any]], *, side: str = "base") -> dict[str, Any]:
    """Return the JSON-ready seed nodes of ``diff`` for a graph of the ``side`` revision.

    ``changed_paths`` holds one path per changed file: the ``side`` path, or the only
    existing one for additions and deletions. ``unmatched_paths`` is the subset that
    seeded no node. ``truncated`` means a bound or a cut-off diff left the result
    incomplete.
    """
    if side not in ("base", "head"):
        raise ValueError("side must be 'base' or 'head'")
    notes = Notes(MAX_WARNINGS)
    if len(diff) > MAX_DIFF_CHARS:
        notes.truncate(f"Diff exceeds {MAX_DIFF_CHARS} characters; the remainder was ignored.")
        diff = diff[: diff.rfind("\n", 0, MAX_DIFF_CHARS) + 1]
    files = parse_diff(diff, notes, max_files=MAX_FILES)
    if diff.strip() and not files:
        notes.warn("No file changes were recognized in the diff.")

    changes = _changes_by_path(files, side, notes)
    graph = index_nodes(nodes, changes, notes, max_nodes=MAX_NODES)
    node_ids: dict[str, None] = {}
    unmatched: list[str] = []
    for path, change in changes.items():
        path_nodes = graph.get(path)
        seeds = seed_path(path, change, path_nodes, notes) if path_nodes else []
        if not seeds:
            unmatched.append(path)
        for node_id in seeds:
            if node_id not in node_ids and len(node_ids) >= MAX_SEED_NODES:
                notes.truncate(f"More than {MAX_SEED_NODES} seed nodes; the remainder was omitted.")
                break
            node_ids[node_id] = None
    return {
        "node_ids": list(node_ids),
        "unmatched_paths": unmatched,
        "changed_paths": list(changes),
        "warnings": notes.warnings,
        "truncated": notes.truncated,
    }


def _changes_by_path(files: list[FileChange], side: str, notes: Notes) -> dict[str, PathChange]:
    changes: dict[str, PathChange] = {}
    for item in files:
        base = side == "base"
        added = item.added or item.copied
        path = item.new_path if added or not base else item.old_path
        if not path:
            notes.warn("A changed file was ignored because its path could not be determined.")
            continue
        change = changes.setdefault(path, PathChange())
        change.sections += 1
        if change.sections == 2:
            notes.warn(f"{path!r} appears more than once; its line numbers may refer to different revisions.")
        if item.incomplete:
            notes.truncate(f"{path!r} has a malformed or cut-off hunk; its changes are incomplete.")
        absent, whole_file = (added, item.deleted) if base else (item.deleted, added)
        if absent:
            state = "added" if base else "deleted"
            notes.warn(f"{path!r} is {state} by the diff and does not exist on the {side} side.")
            continue
        if whole_file:
            change.whole_file = True
            continue
        spans = item.old_spans if base else item.new_spans
        change.spans.extend(spans)
        imprecise = True
        if item.binary:
            notes.warn(f"{path!r} is a binary change without line ranges; only its file node is used.")
        elif item.combined:
            notes.warn(f"{path!r} is a combined merge diff, which is not supported; only its file node is used.")
        elif not spans and not (item.renamed or item.mode_changed or item.incomplete):
            notes.warn(f"{path!r} has no line ranges in the diff; only its file node is used.")
        else:
            imprecise = item.incomplete
        change.file_level = change.file_level or imprecise or item.renamed or item.mode_changed
    return changes
