"""The process-wide facts an evaluation reads: the instance mode, the published custom set and the open draft."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SystemConfig
from ..policy_mode import DEFAULT_MODE, bind_mode_reader

MODE_CONFIG_KEY = "policy_engine.mode"
MODE_OFF = "off"
MODE_SHADOW = "shadow"
MODE_ENFORCE = "enforce"
MODES: tuple[str, ...] = (MODE_OFF, MODE_SHADOW, MODE_ENFORCE)


@dataclass(frozen=True, slots=True)
class RuntimeState:
    mode: str = DEFAULT_MODE
    custom_text: str = ""
    custom_ids: frozenset[str] = frozenset()
    custom_version: int | None = None
    custom_digest: str | None = None
    custom_invalid: bool = False
    loaded_at: float | None = None
    # The open draft (or the version in review) for the draft shadow; empty without one.
    draft_text: str = ""
    draft_ids: frozenset[str] = frozenset()
    draft_version: int | None = None
    draft_digest: str | None = None
    # ``ModelAlias.approved_for``: alias → the categories its catalog entry is approved for. An alias that
    # several gateway providers list gets the categories all of them approve.
    alias_approvals: Mapping[str, frozenset[str]] = field(default_factory=dict)

    @property
    def key(self) -> tuple:
        approvals = tuple(sorted((alias, tuple(sorted(items))) for alias, items in self.alias_approvals.items()))
        return (self.mode, self.custom_digest, self.custom_invalid, self.draft_digest, approvals)


_current = RuntimeState()


def current_state() -> RuntimeState:
    return _current


def publish_state(state: RuntimeState) -> None:
    # Called by ``policy_evaluation.runtime``, which loads the snapshot and is its only writer.
    global _current
    _current = state


bind_mode_reader(lambda: current_state().mode)


def parse_mode(value: object) -> str:
    text = str(value or "").strip().lower()
    return text if text in MODES else DEFAULT_MODE


async def load_mode(db: AsyncSession) -> str:
    row = await db.get(SystemConfig, MODE_CONFIG_KEY)
    return parse_mode(row.value) if row is not None and row.value else DEFAULT_MODE


__all__ = [
    "DEFAULT_MODE",
    "MODES",
    "MODE_CONFIG_KEY",
    "MODE_ENFORCE",
    "MODE_OFF",
    "MODE_SHADOW",
    "RuntimeState",
    "current_state",
    "load_mode",
    "parse_mode",
    "publish_state",
]
