"""Check external work against its original claim before accepting the result."""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def lease_active(started: datetime, now: datetime, duration: timedelta) -> bool:
    """Naive timestamps represent UTC. Expiry permits recovery, never a blind resend."""
    if duration <= timedelta(0):
        raise ValueError("lease duration must be positive")
    return _utc(now) - _utc(started) < duration


def _same(now: Any, then: Any) -> bool:
    """Equality without numeric coercion at any depth: revision 1 is neither True nor 1.0."""
    if type(now) is not type(then):
        return False
    if isinstance(then, dict):
        return (len(now) == len(then) and {(type(key), key) for key in now} == {(type(key), key) for key in then}
                and all(_same(now[key], value) for key, value in then.items()))
    if isinstance(then, (list, tuple)):
        return len(now) == len(then) and all(map(_same, now, then))
    return now == then


@dataclass(frozen=True, slots=True)
class Checkpoint:
    run_id: str
    key: str
    token: str
    state_version: int
    node_id: str | None
    entry: Any
    facts: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # A retired claim reads as no token, so an empty one here would accept an orphaned result.
        if not all((self.run_id, self.key, self.token)):
            raise ValueError("a checkpoint needs a run, key and claim token")
        if type(self.state_version) is not int or self.state_version < 0:
            raise ValueError("invalid state version")
        object.__setattr__(self, "facts", deepcopy(dict(self.facts)))

    def changes(self, *, run_id: str, state_version: int, active: bool, node_id: str | None,
                entry: Any, token: str | None, facts: Mapping[str, Any]) -> list[str]:
        """Report changed fields only. Additional observations are not pinned."""
        checks = (
            ("run_id", run_id, self.run_id),
            ("state_version", state_version, self.state_version),
            ("status", active, True),
            ("node", node_id, self.node_id),
            ("entry", entry, self.entry),
            ("lease", token, self.token),
        )
        changed = [name for name, now, then in checks if not _same(now, then)]
        for name, value in self.facts.items():
            if name not in facts or not _same(facts[name], value):
                changed.append(f"fact:{name}")
        return changed
