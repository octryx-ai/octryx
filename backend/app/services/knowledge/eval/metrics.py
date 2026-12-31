"""Retrieval metrics for one configuration over a golden set. A latency that was not measured stays ``None``."""

from __future__ import annotations

from dataclasses import dataclass, field

# hit@5: share of queries with at least one required piece of evidence in the first five hits. Reports from before
# multi-evidence queries published this value as recall@5.
# recall@5: mean share of a query's required evidence in the first five hits; equals hit@5 for single-evidence queries.
# complete_chain@5: share of queries whose required evidence is all in the first five hits.
CUTOFF = 5


@dataclass(frozen=True, slots=True)
class QueryOutcome:
    query_id: str
    lang: str
    first_correct_rank: int | None
    returned: int
    latency_ms: float | None
    state: str = "ok"
    # One rank per required piece of evidence. Empty for a single-evidence query: its rank is ``first_correct_rank``.
    evidence_ranks: tuple[int | None, ...] = ()

    def __post_init__(self) -> None:
        if self.evidence_ranks and self.first_correct_rank != first_rank(self.evidence_ranks):
            raise ValueError(f"outcome {self.query_id}: first_correct_rank contradicts evidence_ranks")

    @property
    def required_ranks(self) -> tuple[int | None, ...]:
        return self.evidence_ranks or (self.first_correct_rank,)

    def recall_at(self, cutoff: int) -> float:
        ranks = self.required_ranks
        return sum(1 for rank in ranks if rank is not None and rank <= cutoff) / len(ranks)

    def chain_complete_at(self, cutoff: int) -> bool:
        return all(rank is not None and rank <= cutoff for rank in self.required_ranks)


@dataclass(slots=True)
class ConfigurationReport:
    name: str
    outcomes: list[QueryOutcome] = field(default_factory=list)

    def summary(self) -> dict[str, object]:
        answered = [outcome for outcome in self.outcomes if outcome.state == "ok"]
        total = len(self.outcomes) or 1
        ranks = [outcome.first_correct_rank for outcome in self.outcomes]
        latencies = sorted(outcome.latency_ms for outcome in answered if outcome.latency_ms is not None)
        incomplete = [outcome.query_id for outcome in self.outcomes if not outcome.chain_complete_at(CUTOFF)]

        def share(predicate) -> float:
            return round(sum(1 for rank in ranks if predicate(rank)) / total, 3)

        return {
            "configuration": self.name,
            "queries": len(self.outcomes),
            "failed": len(self.outcomes) - len(answered),
            "hit@1": share(lambda rank: rank == 1),
            "hit@5": share(lambda rank: rank is not None and rank <= CUTOFF),
            "recall@5": round(sum(outcome.recall_at(CUTOFF) for outcome in self.outcomes) / total, 3),
            "complete_chain@5": round((len(self.outcomes) - len(incomplete)) / total, 3),
            "mrr@10": round(sum(1 / rank for rank in ranks if rank is not None and rank <= 10) / total, 3),
            "de_hit@1": _lang_share(self.outcomes, "de"),
            "en_hit@1": _lang_share(self.outcomes, "en"),
            "p50_ms": _percentile(latencies, 0.5),
            "p95_ms": _percentile(latencies, 0.95),
            "latency_unknown": len(answered) - len(latencies),
            "misses": [outcome.query_id for outcome in self.outcomes if outcome.first_correct_rank is None],
            "incomplete_chains@5": incomplete,
        }


def _percentile(ordered: list[float], fraction: float) -> float | None:
    if not ordered:
        return None
    return round(ordered[min(len(ordered) - 1, int(len(ordered) * fraction))], 1)


def _lang_share(outcomes: list[QueryOutcome], lang: str) -> float:
    subset = [outcome for outcome in outcomes if outcome.lang == lang]
    if not subset:
        return 0.0
    return round(sum(1 for outcome in subset if outcome.first_correct_rank == 1) / len(subset), 3)


def first_rank(ranks: tuple[int | None, ...]) -> int | None:
    return min((rank for rank in ranks if rank is not None), default=None)


def first_correct_rank(hits: list[tuple[str, str]], *, source_title: str, passage: str) -> int | None:
    needle = passage.casefold()
    for rank, (title, text) in enumerate(hits, start=1):
        if title == source_title and needle in text.casefold():
            return rank
    return None


__all__ = ["CUTOFF", "ConfigurationReport", "QueryOutcome", "first_correct_rank", "first_rank"]
