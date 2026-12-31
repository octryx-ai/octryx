"""Bounded, deterministic breadth-first exploration shared by SQL and offline graphs."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

__all__ = [
    "CODE_DECLARATIONS",
    "FILE_IMPACT_DECLARATIONS",
    "Walk",
    "explore",
    "file_seed_limit",
    "test_candidates",
]

Row = Mapping[str, Any]

# Resource paths retain their own file-level semantics. Code callers may target
# a declaration directly, without a separate file import.
CODE_DECLARATIONS = frozenset(
    {
        "symbol",
        "class",
        "interface",
        "enum",
        "record",
        "constructor",
        "field",
        "method",
        "function",
        "async_function",
        "route",
        "test",
    }
)


# SQL dependencies target declared relations, not the file that creates them.
# Keep these separate from callable operations used to prove HTTP contracts.
FILE_IMPACT_DECLARATIONS = CODE_DECLARATIONS | {"table", "view"}


def validate_limits(depth: int, max_nodes: int) -> None:
    if type(depth) is not int or type(max_nodes) is not int or not (1 <= depth <= 32 and 1 <= max_nodes <= 10_000):
        raise ValueError("out of bounds")


def file_seed_limit(max_nodes: int) -> int:
    """Starting nodes of a file, itself included. The rest of the budget stays free for its dependents."""
    return max(1, max_nodes - max(1, max_nodes // 4))


def test_path(path: str) -> bool:
    parts = path.lower().split("/")
    name = parts[-1]
    return bool(
        {"test", "tests", "__tests__", "spec"} & set(parts[:-1])
        or name.startswith("test_")
        or path.rsplit("/", 1)[-1].endswith(("Test.java", "Tests.java"))
        or any(marker in name for marker in ("_test.", ".test.", ".spec."))
    )


def _edge_order(e: Row, nodes: Mapping[str, Row] | None = None) -> tuple:
    # In the same evidence tier, reserve the first slots for dependencies crossing a file boundary.
    local = False
    if nodes is not None:
        left, right = nodes[e["source_node_id"]], nodes[e["target_node_id"]]
        local = (left.get("repository"), left.get("path")) == (right.get("repository"), right.get("path"))
    return (
        e["relation"] in ("defines", "contains"),
        e.get("confidence") != "EXTRACTED",
        local,
        e["relation"],
        e["source_node_id"],
        e["target_node_id"],
        e["id"],
    )


class Walk:
    """Feed one complete adjacency page per frontier, including one lookahead at the depth bound."""

    def __init__(self, seeds: Iterable[str], *, depth: int = 3, max_nodes: int = 100, direction: str = "incoming"):
        if direction not in ("incoming", "outgoing", "both"):
            raise ValueError("unknown direction")
        validate_limits(depth, max_nodes)
        ids = sorted(set(seeds))
        if not ids or any(not isinstance(key, str) or not key for key in ids):
            raise ValueError("expected non-empty node ids")
        self.depth = depth
        self.max_nodes = max_nodes
        self.direction = direction
        self.reasons: set[str] = set()
        if len(ids) > max_nodes:
            self.reasons.add("seed_limit")
        self.frontier = set(ids[:max_nodes])
        self.parents: dict[str, tuple[str, str] | None] = dict.fromkeys(ids[:max_nodes])
        self.edges: dict[str, Row] = {}
        self.depths = dict.fromkeys(self.frontier, 0)
        self.level = 0

    def advance(
        self, rows: Iterable[Row], *, more: bool = False, nodes: Mapping[str, Row] | None = None
    ) -> None:
        if more:
            self.reasons.add("edge_limit")
        upcoming = set()
        for edge in sorted(rows, key=lambda edge: _edge_order(edge, nodes)):
            left, right = edge["source_node_id"], edge["target_node_id"]
            if left in self.frontier and self.direction != "incoming":
                parent, child = left, right
            elif right in self.frontier and self.direction != "outgoing":
                parent, child = right, left
            else:
                continue
            if child not in self.parents:
                if self.level >= self.depth:
                    self.reasons.add("depth_limit")
                    continue
                if len(self.parents) >= self.max_nodes:
                    self.reasons.add("node_limit")
                    continue
                self.parents[child] = parent, edge["id"]
                self.depths[child] = self.level + 1
                upcoming.add(child)
            if self.level < self.depth:
                self.edges[edge["id"]] = edge
        self.frontier = upcoming
        self.level += 1

    def paths(self, nodes: Mapping[str, Row]) -> list[dict]:
        results = []
        for key, parent in self.parents.items():
            if parent is None:
                continue
            chain, edges = [key], []
            while parent is not None:
                predecessor, edge = parent
                chain.append(predecessor)
                edges.append(edge)
                parent = self.parents[predecessor]
            if not all(node in nodes for node in chain):
                self.reasons.add("missing_endpoint")
                continue
            row = nodes[key]
            relations = [self.edges[e]["relation"] for e in reversed(edges)]
            confidence = [self.edges[e].get("confidence") or "unknown" for e in reversed(edges)]
            evidence = (
                "structure"
                if all(rel in ("defines", "contains") for rel in relations)
                else (
                    "static"
                    if all(c == "EXTRACTED" for c in confidence) and not {"defines", "contains"}.intersection(relations)
                    else "candidate"
                )
            )
            results.append(
                {
                    "node_id": key,
                    "distance": len(edges),
                    "direct": len(edges) == 1,
                    "node_ids": chain[::-1],
                    "edge_ids": edges[::-1],
                    "relations": relations,
                    "evidence": evidence,
                    "reference_lines": [self.edges[e].get("line") for e in reversed(edges)],
                    "confidence": confidence,
                    "path": row.get("path"),
                    "line": row.get("line_start"),
                    "test_candidate": test_path(row.get("path") or "") or row.get("node_type") == "test",
                }
            )
        return results


def explore(
    nodes: Mapping[str, Row],
    edges: Iterable[Row],
    seeds: Iterable[str],
    *,
    direction: str = "incoming",
    depth: int = 3,
    max_nodes: int = 100,
) -> dict:
    seeds = set(seeds)
    walk = Walk(seeds, direction=direction, depth=depth, max_nodes=max_nodes)
    if not seeds.issubset(nodes):
        raise ValueError("unknown seed")
    adjacent = defaultdict(list)
    tests = []
    seen: set[str] = set()
    for edge in edges:
        left, right = edge["source_node_id"], edge["target_node_id"]
        if left not in nodes or right not in nodes or edge["id"] in seen:
            raise ValueError("invalid edge endpoints or duplicate id")
        seen.add(edge["id"])
        if edge["relation"] in {"tested_by", "updates_manifest"}:
            tests.append(edge)
        if direction != "incoming":
            adjacent[left].append(edge)
        if direction != "outgoing":
            adjacent[right].append(edge)
    while walk.frontier:
        page = sorted(
            (e for key in walk.frontier for e in adjacent[key]),
            key=lambda edge: _edge_order(edge, nodes),
        )
        walk.advance(page[:10000], more=len(page) > 10000, nodes=nodes)
    paths = walk.paths(nodes)
    suggestions = test_candidates(nodes, set(walk.parents), tests)
    if len(suggestions) > max_nodes:
        walk.reasons.add("test_limit")
    return {
        "test_candidates": suggestions[:max_nodes],
        "visited": list(walk.parents),
        "paths": paths,
        "edges": list(walk.edges.values()),
        "truncated": bool(walk.reasons),
        "limits_reached": sorted(walk.reasons),
    }


def test_candidates(nodes: Mapping[str, Row], visited: set[str], edges: Iterable[Row]) -> list[dict]:
    """Separate graph-backed evidence from test naming heuristics."""
    matches = {}
    for key in sorted(visited):
        row = nodes[key]
        if row.get("node_type") == "test" or test_path(row.get("path") or ""):
            matches[key] = {
                "node_id": key,
                "path": row.get("path"),
                "line": row.get("line_start"),
                "reason": "test_node" if row.get("node_type") == "test" else "test_path",
            }
    for edge in sorted(edges, key=lambda e: e["id"]):
        target = edge["target_node_id"]
        source = edge["source_node_id"]
        if edge["relation"] == "updates_manifest" and target in visited and source in visited:
            matches.setdefault(source, {
                "node_id": source, "path": nodes[source]["path"], "line": edge.get("line"),
                "reason": "manifest_check", "source_node_id": target, "edge_id": edge["id"],
                "confidence": edge.get("confidence", "unknown"),
            })
        if edge["relation"] == "tested_by" and source in visited and target in nodes:
            row = nodes[target]
            matches[target] = {
                "node_id": target,
                "path": row.get("path"),
                "line": row.get("line_start"),
                "reason": "tested_by",
                "source_node_id": edge["source_node_id"],
                "edge_id": edge["id"],
                "confidence": edge.get("confidence", "unknown"),
            }
    return sorted(matches.values(), key=lambda m: (m["reason"] != "tested_by", m["path"] or "", m["node_id"]))
