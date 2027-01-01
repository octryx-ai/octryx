"""Facts a count needs but an upper layer owns: the owner provides them, this package never imports the owner."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from threading import RLock
from typing import Any, Generic, TypeVar

Source = TypeVar("Source", bound=Callable[..., Any])

logger = logging.getLogger(__name__)

MAX_WAITING = 1000  # counts per fact that wait for an owner
MAX_TEXT = 200  # a metric label is cut there anyway (metric_types)
MAX_CONTROLS = 50
OWNER_NOT_LOADED = "owner_not_loaded"  # the label of a count that could not wait any longer


class OwnerFact(Generic[Source]):
    # A count that comes before its owner is loaded waits. Beyond ``limit`` the oldest is applied with ``substitute``:
    # a process that never loads the owner neither grows nor loses a count. What waits must hold only the bounded values
    # its labels need, never a row, a session or a raw event detail.

    def __init__(self, substitute: Source | None = None, *, limit: int = MAX_WAITING) -> None:
        self._source: Source | None = None
        self._substitute, self._limit = substitute, limit
        self._waiting: deque[Callable[[Source], None]] = deque()
        # Covers taking and applying: each count is applied once, never after a reset; it may itself ask for the fact.
        self._lock = RLock()

    @property
    def waiting(self) -> int:
        return len(self._waiting)

    def provide(self, source: Source) -> None:
        with self._lock:
            self._source = source
            while self._waiting:
                self._apply(self._waiting.popleft(), source)

    def current(self) -> Source | None:
        return self._source

    def when_provided(self, count: Callable[[Source], None]) -> None:
        with self._lock:
            if self._source is not None:
                count(self._source)
                return
            if len(self._waiting) >= self._limit and self._substitute is None:
                raise OverflowError(f"{self._limit} counts already wait for an owner that has no substitute")
            self._waiting.append(count)
            while len(self._waiting) > self._limit and self._substitute is not None:
                self._apply(self._waiting.popleft(), self._substitute)

    def forget_waiting(self) -> None:
        # For a reset of the metrics: what was counted before it must not appear after it.
        with self._lock:
            self._waiting.clear()

    @staticmethod
    def _apply(count: Callable[[Source], None], source: Source) -> None:
        try:
            count(source)
        except Exception as error:  # noqa: BLE001 - a broken count breaks neither the owner's import nor another count
            logger.warning("A waiting metric count failed: %s", type(error).__name__)


def kept_text(value: Any) -> str:
    return str(value)[:MAX_TEXT]


def pause_facts(detail: dict[str, Any]) -> dict[str, Any]:
    # What the owner of PAUSE_LABELS reads of a paused event's detail, and nothing else of it.
    facts: dict[str, Any] = {key: kept_text(detail[key]) for key in ("cause", "code", "failure_class")
                             if detail.get(key)}
    failure, controls = detail.get("last_failure"), detail.get("uncertain_checks")
    if isinstance(failure, dict):
        facts["last_failure"] = {"code": kept_text(failure.get("code") or "")}
    if isinstance(controls, list | tuple):
        facts["uncertain_checks"] = [kept_text(control) for control in controls[:MAX_CONTROLS]]
    return facts


def pause_labels_without_owner(reason: str, _facts: dict[str, Any]) -> tuple[str, str]:
    return OWNER_NOT_LOADED, reason


def prompt_version_without_owner() -> str:
    return OWNER_NOT_LOADED


# (pause reason, event detail or its pause_facts) -> (cause, reason label); owner: the workflow runs' pause causes.
PAUSE_LABELS: OwnerFact[Callable[[str, dict[str, Any]], tuple[str, str]]] = OwnerFact(pause_labels_without_owner)
# () -> version of the shipped prompts; owner: the prompt catalog.
PROMPT_VERSION: OwnerFact[Callable[[], str]] = OwnerFact(prompt_version_without_owner)

__all__ = ["OWNER_NOT_LOADED", "PAUSE_LABELS", "PROMPT_VERSION", "OwnerFact", "kept_text", "pause_facts",
           "pause_labels_without_owner", "prompt_version_without_owner"]
