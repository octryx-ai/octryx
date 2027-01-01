"""One model request across provider retries, transport retries and changes of policy alias."""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal

# The former upper bound for one target (two runtime tries with three wire attempts each).
MAX_MODEL_ATTEMPTS = 6


@dataclass(slots=True)
class TurnAllowance:
    # What the separate turns of one run may use together; each turn still settles its own attempts.

    deadline: float
    max_attempts: int
    attempts: int = 0

    @classmethod
    def lasting(cls, seconds: float, *, max_attempts: int) -> TurnAllowance:
        return cls(time.monotonic() + seconds, max_attempts)

    def expired(self) -> bool:
        return time.monotonic() >= self.deadline

    def spent(self) -> bool:
        return self.attempts >= self.max_attempts


@dataclass(slots=True)
class ModelTurn:
    deadline: float
    max_attempts: int = MAX_MODEL_ATTEMPTS
    turn_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    attempts: int = 0
    attempt_id: str = ""
    sent_attempt_id: str = ""
    closed: bool = False
    possible_charge: bool = False
    authorized_usd: Decimal | None = None
    cost_state: str = "not_sent"
    settlements: dict[str, str] = field(default_factory=dict)
    allowance: TurnAllowance | None = None

    def remaining(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def open_after(self, delay: float) -> bool:
        return not self.closed and self.remaining() > delay

    def permits(self, delay: float = 0.0) -> bool:
        return (self.open_after(delay) and not self.possible_charge and self.attempts < self.max_attempts
                and not (self.allowance and self.allowance.spent()))

    def begin(self) -> None:
        if not self.permits():
            raise TimeoutError("Model turn exhausted")
        self.finish()
        self.attempts += 1
        if self.allowance:
            self.allowance.attempts += 1
        self.attempt_id = str(uuid.uuid4())
        self.cost_state = "reserved"
        _reservation.set(self.attempt_id)

    def before_send(self) -> str:
        # Consume a runtime reservation once, including when a nested client starts its own retry loop. A task left over
        # from an earlier attempt still holds that attempt's id, so it can neither send on the current reservation nor
        # open one of its own; after a settlement only the turn's owner begins again.
        if (not self.open_after(0.0) or self.possible_charge or self.attempt_id in self.settlements
                or _reservation.get() != self.attempt_id):
            raise TimeoutError("Model turn exhausted")
        if self.sent_attempt_id == self.attempt_id:
            self.begin()
        self.sent_attempt_id = self.attempt_id
        self.possible_charge = True
        return self.attempt_id

    def record_outcome(self, attempt_id: str, *, possible_charge: bool) -> None:
        # An answer that arrives after the settlement must not reopen a turn that was closed as possibly charged.
        if attempt_id == self.attempt_id and attempt_id not in self.settlements:
            self.possible_charge = possible_charge

    def finish(self, state: str | None = None) -> None:
        if not self.attempt_id or self.attempt_id in self.settlements:
            return
        self.cost_state = state or ("unknown" if self.possible_charge else "not_served")
        self.settlements[self.attempt_id] = self.cost_state

    def evidence(self) -> dict[str, str | int]:
        return {
            "turn_id": self.turn_id,
            "model_attempt_id": self.attempt_id,
            "model_attempt": self.attempts,
            "cost_state": self.cost_state,
            **({"authorized_usd": str(self.authorized_usd)} if self.authorized_usd is not None else {}),
        }


_current: ContextVar[ModelTurn | None] = ContextVar("model_turn", default=None)
# The attempt this task may send. A child task keeps the value it was started with.
_reservation: ContextVar[str] = ContextVar("model_turn_reservation", default="")
_allowance: ContextVar[TurnAllowance | None] = ContextVar("model_turn_allowance", default=None)


def current_turn() -> ModelTurn | None:
    return _current.get()


@contextmanager
def turn_allowance(allowance: TurnAllowance) -> Iterator[TurnAllowance]:
    # Applies to turns opened inside; a turn that is already open keeps the bounds it was opened with.
    token = _allowance.set(allowance)
    try:
        yield allowance
    finally:
        _allowance.reset(token)


@contextmanager
def model_turn(seconds: float, *, max_attempts: int = MAX_MODEL_ATTEMPTS) -> Iterator[ModelTurn]:
    turn = current_turn()
    if turn is not None:
        turn.deadline = min(turn.deadline, time.monotonic() + seconds)
        turn.max_attempts = min(turn.max_attempts, max_attempts)
        yield turn
        return
    allowance = _allowance.get()
    deadline = time.monotonic() + seconds
    turn = ModelTurn(min(deadline, allowance.deadline) if allowance else deadline, max_attempts, allowance=allowance)
    token = _current.set(turn)
    held = _reservation.set("")
    try:
        yield turn
    finally:
        turn.closed = True
        turn.finish()
        _reservation.reset(held)
        _current.reset(token)
