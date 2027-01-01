"""Deterministic traversal and routing of a directed workflow graph."""

from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

EDGE_NEXT = "next"
EDGE_LOOP = "loop"


@dataclass(frozen=True, slots=True)
class Node:
    id: str
    kind: str
    title: str = ""
    config: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Edge:
    id: str
    source: str
    target: str
    kind: str = EDGE_NEXT
    when: str | None = None
    max_iterations: int | None = None
    title: str = ""


def topological_order(node_ids: Iterable[str], edges: Iterable[Edge]) -> list[str] | None:
    """Return a stable forward order, or None for a cycle. Ignore edges with unknown endpoints."""
    incoming = dict.fromkeys(node_ids, 0)
    outgoing: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        if edge.kind == EDGE_NEXT and edge.source in incoming and edge.target in incoming:
            outgoing[edge.source].append(edge.target)
            incoming[edge.target] += 1
    ready = deque(key for key, count in incoming.items() if count == 0)
    order = []
    while ready:
        current = ready.popleft()
        order.append(current)
        for target in outgoing.get(current, ()):
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
    return order if len(order) == len(incoming) else None


def ancestors(node_id: str, edges: Iterable[Edge]) -> set[str]:
    """Follow forward edges backwards. An explicit loop never creates a prerequisite."""
    parents: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        if edge.kind == EDGE_NEXT:
            parents[edge.target].append(edge.source)
    seen: set[str] = set()
    stack = [node_id]
    while stack:
        for parent in parents.get(stack.pop(), ()):
            if parent not in seen:
                seen.add(parent)
                stack.append(parent)
    return seen


def select_exit(edges: Iterable[Edge], node_id: str, result: str | None) -> Edge | None:
    """Select the first exact match in definition order. None selects an unconditional exit."""
    return next((edge for edge in edges if edge.source == node_id and edge.when == result), None)
