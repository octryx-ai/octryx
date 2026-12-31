"""Files that depend on any of several changed files, found in one bounded walk over one joined graph."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .traversal import (
    FILE_IMPACT_DECLARATIONS,
    Row,
    _edge_order,
    file_seed_limit,
    test_candidates,
    validate_limits,
)

Location = tuple[str, str, str]

_STRUCTURE = frozenset({"defines", "contains"})
# A file is affected when a changed file other than itself reaches it. Of any two origins at least one is another
# file, so two per node answer that for every file, and the walk stays linear however many files changed.
_ORIGINS = 2


@dataclass
class _Reached:
    """The changed files that reach a node, by containment alone or through at least one dependency."""

    structural: set[Location] = field(default_factory=set)
    dependent: set[Location] = field(default_factory=set)

    def accepts(self, dependent: bool, origin: Location) -> bool:
        known = [self.dependent] if dependent else [self.dependent, self.structural]
        return all(origin not in origins and len(origins) < _ORIGINS for origins in known)

    def add(self, dependent: bool, origin: Location) -> None:
        (self.dependent if dependent else self.structural).add(origin)


def trace_changed_files(
    nodes: Mapping[str, Row],
    edges: Iterable[Row],
    files: Iterable[Location],
    *,
    depth: int,
    max_nodes: int,
    max_files: int,
) -> dict[str, list]:
    """Return the union over ``files``, each a repository, a revision and a path.

    ``analyzed_files`` holds the inputs the graph has a file node for. Any other input was not looked at.
    """
    validate_limits(depth, max_nodes)
    if type(max_files) is not int or max_files < 1:
        raise ValueError("out of bounds")
    reasons: set[str] = set()
    seeds = _seeds(nodes, set(files))
    room = file_seed_limit(max_nodes)
    if len(seeds) > room:
        reasons.add("seed_limit")
        seeds = seeds[:room]

    incoming: dict[str, list[Row]] = defaultdict(list)
    tests = []
    for edge in edges:
        # ``tested_by`` points from code to its test, so the code does not depend on that test.
        if edge["relation"] == "tested_by":
            tests.append(edge)
        else:
            incoming[edge["target_node_id"]].append(edge)
            if edge["relation"] == "updates_manifest":
                tests.append(edge)

    reached, affected = _walk(nodes, incoming, seeds, depth, max_nodes, reasons)
    nearest = sorted(affected, key=lambda location: (affected[location], location))
    candidates = list(
        dict.fromkeys(_location(nodes[item["node_id"]]) for item in test_candidates(nodes, set(reached), tests))
    )
    if len(nearest) > max_files:
        reasons.add("file_limit")
    if len(candidates) > max_files:
        reasons.add("test_limit")
    return {
        "analyzed_files": _rows(_location(nodes[key]) for key in seeds if nodes[key]["node_type"] == "file"),
        "affected_files": _rows(nearest[:max_files]),
        "test_candidates": _rows(candidates[:max_files]),
        "limits_reached": sorted(reasons),
    }


def _seeds(nodes: Mapping[str, Row], wanted: set[Location]) -> list[str]:
    """File nodes first, so that a limit cuts declarations before it cuts a whole file."""
    indexed = {_location(node) for node in nodes.values() if node["node_type"] == "file"} & wanted
    found = [
        (node["node_type"] != "file", _location(node), key)
        for key, node in nodes.items()
        if (node["node_type"] == "file" or node["node_type"] in FILE_IMPACT_DECLARATIONS) and _location(node) in indexed
    ]
    return [key for _, _, key in sorted(found)]


def _walk(
    nodes: Mapping[str, Row],
    incoming: Mapping[str, list[Row]],
    seeds: list[str],
    depth: int,
    max_nodes: int,
    reasons: set[str],
) -> tuple[dict[str, _Reached], dict[Location, int]]:
    """Walk to the dependents of all seeds at once. Return the reached nodes, and the distance of affected files."""
    reached = {key: _Reached(structural={_location(nodes[key])}) for key in seeds}
    frontier = {key: [(False, _location(nodes[key]))] for key in seeds}
    affected: dict[Location, int] = {}
    # One level past the depth only looks whether something was left out there.
    for level in range(1, depth + 2):
        page = sorted(
            (edge for key in frontier for edge in incoming.get(key, ())), key=lambda edge: _edge_order(edge, nodes)
        )
        upcoming: dict[str, list[tuple[bool, Location]]] = defaultdict(list)
        for edge in page:
            key = edge["source_node_id"]
            location = _location(nodes[key])
            for carried, origin in frontier[edge["target_node_id"]]:
                dependent = carried or edge["relation"] not in _STRUCTURE
                known = reached.get(key)
                if known is not None and not known.accepts(dependent, origin):
                    continue
                if level > depth:
                    reasons.add("depth_limit")
                    return reached, affected
                if known is None:
                    if len(reached) >= max_nodes:
                        reasons.add("node_limit")
                        break
                    known = reached[key] = _Reached()
                known.add(dependent, origin)
                upcoming[key].append((dependent, origin))
                if dependent and origin != location:
                    affected.setdefault(location, level)
        if not upcoming:
            break
        frontier = upcoming
    return reached, affected


def _location(node: Row) -> Location:
    return node["repository"], node["revision"], node["path"]


def _rows(locations: Iterable[Location]) -> list[dict[str, Any]]:
    return [
        {"repository": repository, "revision": revision, "path": path}
        for repository, revision, path in sorted(set(locations))
    ]


__all__ = ["Location", "trace_changed_files"]
