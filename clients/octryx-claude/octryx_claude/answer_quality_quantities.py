"""Keep an approximate measurement distinct from a forecast, without storing passage text."""

from __future__ import annotations

import re

from .answer_quality_text import _cited, _digest, _sentences

_VALUE = re.compile(
    r"(?<![\w.,-])(\d+(?:[.,]\d+)?)\s*(%|[kmgt]?i?b|ms|[µμu]s|s|min|hours?|seconds?|sekunden|stunden)(?!\w)",
    re.I,
)
_MEASURE = re.compile(r"\b(?:measured|measurements?|gemessen\w*|messwert\w*|messung\w*)\b", re.I)
_ESTIMATE = re.compile(
    r"\b(?:estimat(?:ed?|es|ion)|projected|forecast|geschätzt\w*|schätzung\w*|prognostiziert\w*)\b", re.I,
)
_NEGATED = re.compile(r"\b(?:not|never|no|nicht|nie|kein\w*)\s+(?:yet\s+)?$", re.I)


def _marks(sentence: str, salt: str):
    kinds = {kind for kind, pattern in (("measured", _MEASURE), ("estimated", _ESTIMATE))
             for match in pattern.finditer(sentence) if not _NEGATED.search(sentence[:match.start()])}
    if len(kinds) != 1:
        return
    for value, unit in _VALUE.findall(sentence):
        yield _digest(salt + ":quantity:" + value.replace(",", ".") + unit.casefold())[:24], next(iter(kinds))


def quantity_marks(excerpts: dict[str, str], salt: str) -> dict:
    result = {}
    for key, text in excerpts.items():
        marks = {}
        for sentence in _sentences(text):
            for token, kind in _marks(sentence, salt):
                if len(marks) >= 128 and token not in marks:
                    continue
                marks[token] = kind if marks.get(token, kind) == kind else "ambiguous"
        if marks:
            result[key] = marks
    return result


def quantity_conflict(answer: str, records: list[dict], salt: str) -> bool:
    for sentence in _sentences(answer):
        keys = _cited(sentence)
        for token, kind in _marks(sentence, salt):
            sources = {basis for record in records for key in keys
                       if (basis := record.get("quantities", {}).get(key, {}).get(token))}
            if sources and sources.isdisjoint({kind, "ambiguous"}) and len(sources) == 1:
                return True
    return False
