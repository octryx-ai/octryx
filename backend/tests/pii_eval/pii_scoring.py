"""Score predicted PII spans against the labelled sample: per type, type-agnostic, and characters left unmasked."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .pii_values import ENTITY_TYPES


@dataclass(frozen=True, slots=True)
class Span:
    type: str
    start: int
    end: int

    def overlaps(self, other: Span) -> bool:
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True)
class Scored:
    gold: tuple[Span, ...]
    predicted: tuple[Span, ...]
    lang: str


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _counts(items: Sequence[Scored], typed: bool) -> dict[str, int]:
    predicted = hit_predictions = gold = hit_gold = 0
    for item in items:
        predicted += len(item.predicted)
        gold += len(item.gold)
        hit_predictions += sum(any(p.overlaps(g) and (not typed or p.type == g.type) for g in item.gold)
                               for p in item.predicted)
        hit_gold += sum(any(p.overlaps(g) and (not typed or p.type == g.type) for p in item.predicted)
                        for g in item.gold)
    return {"predicted": predicted, "hit_predictions": hit_predictions, "gold": gold, "hit_gold": hit_gold}


def _metrics(counts: dict[str, int]) -> dict[str, object]:
    precision = _ratio(counts["hit_predictions"], counts["predicted"])
    recall = _ratio(counts["hit_gold"], counts["gold"])
    f1 = round(2 * precision * recall / (precision + recall), 3) if precision and recall else None
    return {"precision": precision, "recall": recall, "f1": f1, **counts}


def _only(items: Sequence[Scored], kind: str) -> list[Scored]:
    return [Scored(tuple(g for g in item.gold if g.type == kind), tuple(p for p in item.predicted if p.type == kind),
                   item.lang) for item in items]


def _unmasked_chars(items: Sequence[Scored]) -> dict[str, object]:
    # What masking leaves readable is what leaks, so partial hits (a street without its city) count here.
    total = covered = 0
    for item in items:
        for gold in item.gold:
            total += gold.end - gold.start
            covered += sum(any(p.start <= index < p.end for p in item.predicted)
                           for index in range(gold.start, gold.end))
    return {"gold_chars": total, "masked_share": _ratio(covered, total)}


def _false_alarms(items: Sequence[Scored]) -> dict[str, object]:
    negatives = [item for item in items if not item.gold]
    flagged = sum(bool(item.predicted) for item in negatives)
    return {"negative_texts": len(negatives), "flagged": flagged, "rate": _ratio(flagged, len(negatives))}


def score(items: Iterable[Scored]) -> dict[str, object]:
    everything = list(items)
    report: dict[str, object] = {}
    for scope in ("all", *sorted({item.lang for item in everything})):
        chosen = [item for item in everything if scope == "all" or item.lang == scope]
        report[scope] = {
            "any_pii": _metrics(_counts(chosen, typed=False)),
            "per_type": {kind: _metrics(_counts(_only(chosen, kind), typed=True)) for kind in ENTITY_TYPES},
            "characters": _unmasked_chars(chosen),
            "false_alarms": _false_alarms(chosen),
        }
    return report


__all__ = ["Scored", "Span", "score"]
