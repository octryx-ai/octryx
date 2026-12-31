"""Operations records as typed nodes and edges, from their structured fields only."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime

from .facts import Extraction, NodeRef, SpanRef
from .tickets import ticket_key, ticket_mentions

RECORD_HEADING = re.compile(r"\A\s*# (?P<number>[A-Z][A-Z0-9]*(?:-[0-9]+|[0-9]+)): (?P<title>[^\n]*)")
_FACT = re.compile(r"^- (?P<label>[A-Za-z][A-Za-z /]{0,40}): (?P<value>[^\n]+)$", re.MULTILINE)

Cite = Callable[[int], SpanRef]


def record_facts(text: str) -> dict[str, tuple[str, int]]:
    head = text.split("\n## ", 1)[0]
    return {m.group("label"): (m.group("value").strip(), m.start()) for m in _FACT.finditer(head)}


def record_timestamp(value: str) -> str | None:
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return datetime.strptime(value.strip(), pattern).isoformat()
        except ValueError:
            continue
    return None


def _ticket(extraction: Extraction, node_type: str, number: str, cite: SpanRef) -> NodeRef:
    return extraction.node(node_type, ticket_key(node_type, number), number, cite, number=number, stub=True)


def link_ticket_mentions(
    extraction, record: NodeRef, text: str, own: str, cite: Cite, profile, patterns, causes=frozenset()
):
    for node_type, number, offset in ticket_mentions(text, profile, patterns)[: profile.max_mentions_per_record + 1]:
        if number == own:
            continue
        target = _ticket(extraction, node_type, number, cite(offset))
        kind = "caused_by" if number in causes else "mentions"
        extraction.edge(kind, record, target, cite(offset))


__all__ = ["Cite", "RECORD_HEADING", "link_ticket_mentions", "record_facts", "record_timestamp"]
