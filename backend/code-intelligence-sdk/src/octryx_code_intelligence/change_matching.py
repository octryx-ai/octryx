"""Match changed line spans to the graph nodes of one file."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .change_model import Notes, PathChange, Span

_END = 1 << 62


@dataclass(slots=True)
class PathNodes:
    starts: dict[str, int] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)
    routes: dict[Span, list[str]] = field(default_factory=dict)
    symbols: dict[Span, list[str]] = field(default_factory=dict)
    unlocated: int = 0
    open_ended: int = 0


def _line(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def index_nodes(
    nodes: Iterable[Mapping[str, Any]], paths: Collection[str], notes: Notes, *, max_nodes: int
) -> dict[str, PathNodes]:
    graph: dict[str, PathNodes] = {}
    if not paths:
        return graph
    for count, node in enumerate(nodes):
        if count >= max_nodes:
            notes.truncate(f"More than {max_nodes} graph nodes; the remainder was not matched.")
            break
        path = node.get("path")
        if not isinstance(path, str) or (path := path.removeprefix("./")) not in paths:
            continue
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id:
            notes.warn(f"{path!r} has graph nodes without a usable id; they were ignored.")
            continue
        entry = graph.setdefault(path, PathNodes())
        if node_id in entry.starts:
            continue
        node_type = node.get("node_type")
        start, end = _line(node.get("line_start")), _line(node.get("line_end"))
        entry.starts[node_id] = 0 if node_type == "file" else start or 0
        if node_type == "file":
            entry.files.append(node_id)
        elif start is None:
            entry.unlocated += 1
        else:
            if end is None or end < start:
                entry.open_ended += 1
                end = start
            group = entry.routes if node_type == "route" else entry.symbols
            group.setdefault((start, end), []).append(node_id)
    return graph


def seed_path(path: str, change: PathChange, nodes: PathNodes, notes: Notes) -> list[str]:
    seeds: set[str] = set()
    file_scope = change.file_level
    if change.whole_file:
        seeds.update(nodes.starts)
    elif change.spans:
        if nodes.unlocated:
            notes.warn(f"{path!r} has {nodes.unlocated} graph node(s) without a start line that cannot be matched.")
        if nodes.open_ended:
            notes.warn(f"{path!r} has {nodes.open_ended} graph node(s) without a valid end line, matched on one line.")
        touched = _Touched(change.spans)
        hits, outside = _innermost(path, nodes.symbols, touched, notes)
        file_scope = file_scope or outside
        for span in hits:
            seeds.update(nodes.symbols[span])
            if len(nodes.symbols[span]) > 1:
                notes.warn(f"{path!r} has several nodes on lines {span[0]}-{span[1]}; all of them are used.")
        # A route is a point on its handler, so it never hides the symbol around it.
        for (start, end), route_ids in nodes.routes.items():
            if touched.overlaps(2 * start, 2 * end):
                seeds.update(route_ids)
    if file_scope and not change.whole_file:
        seeds.update(nodes.files)
        if not nodes.files:
            notes.warn(f"{path!r} has a file-level or module-scope change but no file node.")
        elif len(nodes.files) > 1:
            notes.warn(f"{path!r} has several file nodes; all of them are used.")
    return sorted(seeds, key=lambda node_id: (nodes.starts[node_id], node_id))


class _Touched:
    """Changed positions of one file.

    Line ``n`` sits at coordinate ``2n`` and the gap after it at ``2n + 1``, so a gap is
    inside a symbol only when the lines on both sides of it are.
    """

    def __init__(self, spans: Iterable[Span]) -> None:
        self.gaps: list[int] = []
        self._starts: list[int] = []
        self._ends: list[int] = []
        for first, last in sorted(set(spans)):
            if last < first:
                self.gaps.append(2 * first - 1)
            elif self._ends and first <= self._ends[-1] + 1:
                self._ends[-1] = max(self._ends[-1], last)
            else:
                self._starts.append(first)
                self._ends.append(last)

    def overlaps(self, low: int, high: int) -> bool:
        gap = bisect_left(self.gaps, low)
        if gap < len(self.gaps) and self.gaps[gap] <= high:
            return True
        first, last = (low + 1) // 2, high // 2
        candidate = bisect_right(self._starts, last) - 1
        return first <= last and candidate >= 0 and self._ends[candidate] >= first


def _innermost(path: str, symbols: Mapping[Span, list[str]], touched: _Touched, notes: Notes) -> tuple[set[Span], bool]:
    """Return the innermost touched symbol spans and whether any change is outside all symbols."""
    ordered = sorted(symbols, key=lambda span: (span[0], -span[1]))
    cuts = sorted({0, *(2 * start for start, _ in ordered), *(2 * end + 1 for _, end in ordered)})
    hits: set[Span] = set()
    outside = False
    active: list[Span] = []
    position = 0
    for index, low in enumerate(cuts):
        while position < len(ordered) and 2 * ordered[position][0] <= low:
            active.append(ordered[position])
            position += 1
        high = cuts[index + 1] - 1 if index + 1 < len(cuts) else _END
        if not touched.overlaps(low, high):
            continue
        active = [span for span in active if 2 * span[1] >= low]
        tightest: list[Span] = []
        for span in reversed(active):
            if not tightest or span[1] < tightest[-1][1]:
                tightest.append(span)
        if len(tightest) > 1:
            notes.warn(f"{path!r} has partially overlapping symbols on changed lines; all of them are used.")
        hits.update(tightest)
        outside = outside or not tightest

    # Text at the gap right after a block may extend that block or follow it.
    ending = {end: (start, end) for start, end in ordered if end > start}
    for gap in touched.gaps:
        span = ending.get(gap // 2)
        if span is not None:
            hits.add(span)
            notes.warn(f"{path!r} changes directly after line {span[1]}, where a symbol ends; that symbol is included.")
    return hits, outside
