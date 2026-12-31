"""Strongly connected components of a directed graph, without recursion."""

from collections import defaultdict
from collections.abc import Iterable


def _finish_order(graph: dict[str, set[str]]) -> list[str]:
    seen: set[str] = set()
    order = []
    for root in list(graph):
        stack = [(root, False)]
        while stack:
            node, finished = stack.pop()
            if finished:
                order.append(node)
            elif node not in seen:
                seen.add(node)
                stack.append((node, True))
                stack.extend((target, False) for target in graph[node] if target not in seen)
    return order


def components(edges: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Map every node to a representative that exactly the nodes on a common cycle share."""
    forward, backward = defaultdict(set), defaultdict(set)
    for source, target in edges:
        forward[source].add(target)
        backward[target].add(source)
        forward.setdefault(target, set())
        backward.setdefault(source, set())
    component: dict[str, str] = {}
    for root in reversed(_finish_order(forward)):
        stack = [root]
        while stack:
            node = stack.pop()
            if node not in component:
                component[node] = root
                stack.extend(backward[node])
    return component
