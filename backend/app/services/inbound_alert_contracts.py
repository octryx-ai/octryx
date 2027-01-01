"""How a stored inbound alert writes its instants, how many occurrences it holds and which evidence families its target
may require, for intake and for its readers."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

MAX_OCCURRENCES = 50
EVIDENCE_FAMILIES = ("kubernetes", "logs", "metrics", "ci_deploy", "tickets", "knowledge")
# Offered only while the provider that answers it is installed (``inbound_alerts.targets``).
PROVIDER_FAMILIES = frozenset({"kubernetes"})


def parse_instant(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    parsed = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    # Some senders write ``0001-01-01T00:00:00Z`` as the end of a firing alert: no instant.
    return parsed if parsed.year > 1970 else None


def iso_instant(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


__all__ = ["EVIDENCE_FAMILIES", "MAX_OCCURRENCES", "PROVIDER_FAMILIES", "iso_instant", "parse_instant"]
