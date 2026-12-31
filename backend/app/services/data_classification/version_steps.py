"""What the version workflow needs from the services that build on the classification; the caller passes it in."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .policy_rules import ClassificationPolicy


@dataclass(frozen=True, slots=True)
class VersionSteps:
    # The saved policy test cases, answered under the draft the caller has put in scope.
    run_cases: Callable[[AsyncSession], Awaitable[dict[str, Any]]]
    # Decides the pending approval of a version; ``None`` when it was already decided.
    decide_approval: Callable[..., Awaitable[Any]]
    read_policy: Callable[[AsyncSession], Awaitable[ClassificationPolicy]]
    read_model_levels: Callable[[AsyncSession], Awaitable[Sequence[tuple[str, str]]]]


__all__ = ["VersionSteps"]
