"""What an enforcement point reads of a Workspace's resolved classification, whichever service resolved it."""

from __future__ import annotations

from typing import Protocol


class ResolvedClassification(Protocol):
    @property
    def classification(self) -> str: ...

    @property
    def resolved(self) -> bool: ...

    @property
    def rank(self) -> int | None: ...


__all__ = ["ResolvedClassification"]
