"""Versioned by the host profile. Observations never modify approved rules."""

from collections.abc import Iterable
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter

from .cycles import components

__all__ = ["SchemaRules"]


def _rows(raw: object, width: int) -> tuple:
    if not isinstance(raw, list) or len(raw) > 1000:
        raise ValueError("Expected a bounded list of rules")
    rows = []
    for row in raw:
        if not isinstance(row, list) or len(row) != width:
            raise ValueError("Wrong number of rule elements")
        if not all(type(v) is str and v == v.strip() and 0 < len(v) <= 100 for v in row):
            raise ValueError("Expected short, nonempty labels")
        rows.append(tuple(row))
    return tuple(sorted(set(rows)))


@dataclass(frozen=True, slots=True)
class SchemaRules:
    broader: tuple[tuple[str, str], ...] = ()
    relations: tuple[tuple[str, str, str], ...] = ()

    @classmethod
    def parse(cls, raw: object) -> "SchemaRules":
        if not isinstance(raw, dict) or raw.keys() - {"broader", "relations"}:
            raise ValueError("Invalid schema rules")
        return cls(_rows(raw.get("broader", []), 2), _rows(raw.get("relations", []), 3))

    def __post_init__(self) -> None:
        graph = TopologicalSorter()
        for child, parent in self.broader:
            graph.add(child.casefold(), parent.casefold())
        try:
            graph.prepare()
        except CycleError:
            raise ValueError("Cyclic taxonomy") from None

    def cyclic_pairs(self, observed: Iterable[tuple[str, str]]) -> frozenset[tuple[str, str]]:
        """Observed pairs that lie on a cycle once observations and approved rules are read together."""
        pairs = tuple(observed)
        component = components((a.casefold(), b.casefold()) for a, b in (*pairs, *self.broader))
        return frozenset(p for p in pairs if component[p[0].casefold()] == component[p[1].casefold()])

    def classify(self, source: str, relation: str, target: str) -> str:
        if not self.relations:
            return "unconstrained"
        return "allowed" if (source, relation, target) in self.relations else "violation"
