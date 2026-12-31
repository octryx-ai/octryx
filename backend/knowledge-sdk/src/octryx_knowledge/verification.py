"""Review status of a confirmed claim. Source access is enforced by the host."""
from __future__ import annotations

from datetime import date
from typing import Literal

__all__ = ["Reason", "review_reason"]

Reason = Literal["changed", "expired", "current", "retired"]


def review_reason(*, verified_key: str, current_key: str | None, valid_until: date | None,
                  today: date, retired: bool) -> Reason:
    """A new source revision requires review even before the scheduled date."""
    if retired:
        return "retired"
    if not current_key or verified_key != current_key:
        return "changed"
    if valid_until is not None and valid_until <= today:
        return "expired"
    return "current"
