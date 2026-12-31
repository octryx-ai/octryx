"""Golden sets for retrieval evaluation. A hit is correct only when it cites the expected source and contains the
expected passage. A question that needs several pieces of evidence lists the further ones in ``additional_evidence``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

GOLDEN_DIR = Path(__file__).parent / "golden"


@dataclass(frozen=True, slots=True)
class GoldenSource:
    key: str
    file: str
    title: str
    url: str
    products: str
    version: str | None


@dataclass(frozen=True, slots=True)
class GoldenEvidence:
    source: str
    passage: str
    alternatives: tuple[GoldenEvidence, ...] = ()


def _alternatives(raw: dict) -> tuple[GoldenEvidence, ...]:
    return tuple(GoldenEvidence(entry["source"], entry["passage"]) for entry in raw.get("alternatives", ()))


@dataclass(frozen=True, slots=True)
class GoldenQuery:
    id: str
    lang: str
    question: str
    source: str
    passage: str
    products: tuple[str, ...] = ()
    version: str | None = None
    additional_evidence: tuple[GoldenEvidence, ...] = ()

    alternatives: tuple[GoldenEvidence, ...] = ()

    @property
    def required_evidence(self) -> tuple[GoldenEvidence, ...]:
        return (GoldenEvidence(self.source, self.passage, self.alternatives), *self.additional_evidence)


@dataclass(frozen=True, slots=True)
class GoldenSet:
    corpus: str
    sources: dict[str, GoldenSource]
    queries: tuple[GoldenQuery, ...]


def load_golden_set(name: str) -> GoldenSet:
    raw = json.loads((GOLDEN_DIR / f"{name}.json").read_text(encoding="utf-8"))
    sources = {
        key: GoldenSource(
            key=key,
            file=value["file"],
            title=value["title"],
            url=value["url"],
            products=value["products"],
            version=value.get("version"),
        )
        for key, value in raw["sources"].items()
    }
    queries = tuple(
        GoldenQuery(
            id=item["id"],
            lang=item["lang"],
            question=item["question"],
            source=item["source"],
            passage=item["passage"],
            alternatives=_alternatives(item),
            products=tuple(item.get("products") or ()),
            version=item.get("version"),
            additional_evidence=tuple(
                GoldenEvidence(entry["source"], entry["passage"], _alternatives(entry))
                for entry in item.get("additional_evidence") or ()
            ),
        )
        for item in raw["queries"]
    )
    if len({query.id for query in queries}) != len(queries):
        raise ValueError("duplicate golden query id")
    unknown = sorted({item.source for query in queries for item in _all_options(query)} - set(sources))
    if unknown:
        raise ValueError(f"golden queries name undeclared sources: {unknown}")
    for query in queries:
        _check_evidence(query)
    return GoldenSet(corpus=raw["corpus"], sources=sources, queries=queries)


def _all_options(query: GoldenQuery) -> list[GoldenEvidence]:
    return [item for group in query.required_evidence for item in (group, *group.alternatives)]


def _check_evidence(query: GoldenQuery) -> None:
    # A blank passage would match every hit of its source; a repeated one would count one finding twice.
    evidence = _all_options(query)
    if any(not entry.passage.strip() for entry in evidence):
        raise ValueError(f"golden query {query.id} has a blank passage")
    if len({(entry.source, entry.passage.casefold()) for entry in evidence}) != len(evidence):
        raise ValueError(f"golden query {query.id} repeats a piece of evidence")


__all__ = ["GOLDEN_DIR", "GoldenEvidence", "GoldenQuery", "GoldenSet", "GoldenSource", "load_golden_set"]
