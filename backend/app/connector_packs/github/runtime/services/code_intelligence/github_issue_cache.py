"""Answers of GitHub kept in process for a short time, per person, Workspace, connection and issue."""

from __future__ import annotations

from dataclasses import dataclass, field
from time import monotonic
from typing import NamedTuple

Target = tuple[str, str, int]

ANSWER_SECONDS = 120.0
MAX_ENTRIES = 256
MAX_CHARS = 4_000_000


# Names a connection by its id, never by its token.
class Scope(NamedTuple):
    user_id: str
    workspace: str
    connection_id: str


@dataclass(frozen=True, slots=True)
class Answer:
    evidence: dict[str, str] | None = field(repr=False)  # None: GitHub answered, and there is nothing to use.
    expires: float

    @property
    def chars(self) -> int:
        return sum(map(len, self.evidence.values())) if self.evidence else 0


# Holds no permission: the caller authorizes every target again before it asks here.
class IssueCache:
    def __init__(self) -> None:
        self._answers: dict[tuple[Scope, Target], Answer] = {}
        self._paused: dict[Scope, float] = {}

    def lookup(self, scope: Scope, target: Target) -> Answer | None:
        self._drop_expired()
        return self._answers.get((scope, target))

    def remember(self, scope: Scope, target: Target, evidence: dict[str, str] | None) -> None:
        self._drop_expired()
        self._answers.pop((scope, target), None)
        self._answers[scope, target] = Answer(dict(evidence) if evidence else None, monotonic() + ANSWER_SECONDS)
        chars = sum(answer.chars for answer in self._answers.values())
        while len(self._answers) > MAX_ENTRIES or chars > MAX_CHARS:
            chars -= self._answers.pop(next(iter(self._answers))).chars

    def pause(self, scope: Scope, seconds: float) -> None:
        self._drop_expired()
        self._paused.pop(scope, None)
        self._paused[scope] = monotonic() + seconds
        if len(self._paused) > MAX_ENTRIES:
            self._paused.pop(next(iter(self._paused)))

    def is_paused(self, scope: Scope) -> bool:
        return self._paused.get(scope, 0.0) > monotonic()

    def _drop_expired(self) -> None:
        now = monotonic()
        self._answers = {key: answer for key, answer in self._answers.items() if answer.expires > now}
        self._paused = {scope: until for scope, until in self._paused.items() if until > now}


__all__ = ["Answer", "IssueCache", "Scope", "Target"]
