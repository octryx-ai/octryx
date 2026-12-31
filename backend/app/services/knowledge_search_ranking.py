"""Keyword ranking and the injected row permission, shared by the chunk search and the graph search."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

# Graph nodes, edges, claims or chunks -> the ones this reader may see, in the same order.
RowFilter = Callable[[Sequence[Any]], Awaitable[list[Any]]]
_BATCH = 100

_QUERY_STOPWORDS = {
    "and", "any", "are", "can", "current", "did", "does", "for", "from", "have",
    "how", "its", "last", "made", "the", "their", "this", "updated",
    "version", "was", "what", "when", "where", "which", "who", "why",
    "with", "you",
}


def _terms(text: str) -> list[str]:
    return [
        term
        for term in " ".join(str(text or "").lower().split()).split()
        if len(term) >= 3 and term.strip("'\"?.,:;()") not in _QUERY_STOPWORDS
    ]


def keyword_signal(query: str, haystack: str, *, name: str = "") -> float:
    needle = " ".join(str(query or "").lower().split())
    haystack = str(haystack or "").lower()
    if not needle or not haystack:
        return 0.0
    normalized_name = " ".join(str(name or "").lower().split())
    # Word-boundary match: 'gitops' must not fire inside 'demo-shop-gitops'.
    if len(normalized_name) >= 4 and re.search(rf"(?<![\w-]){re.escape(normalized_name)}(?![\w-])", needle):
        return 1.0
    if needle in haystack:
        return 1.0
    terms = _terms(needle)
    if not terms:
        return 0.0
    matched = sum(1 for term in terms if term.strip("'\"?.,:;()") in haystack)
    if matched == len(terms):
        return 0.7
    return 0.5 * (matched / len(terms))


async def visible_scored(
    scored: Sequence[tuple[Any, float]], limit: int, visible: RowFilter | None
) -> list[tuple[Any, float]]:
    if visible is None:
        return list(scored[:limit])
    kept: list[tuple[Any, float]] = []
    for start in range(0, len(scored), _BATCH):
        batch = scored[start : start + _BATCH]
        allowed = {row.id for row in await visible([row for row, _ in batch])}
        kept += [item for item in batch if item[0].id in allowed]
        if len(kept) >= limit:
            break
    return kept[:limit]


__all__ = ["RowFilter", "keyword_signal", "visible_scored"]
