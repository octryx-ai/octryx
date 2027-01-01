"""The model turn's bounds on its own clock: the shared allowance, the deadline and the attempt settlement."""

from __future__ import annotations

import pytest

from app.services.model_dispatch import turn as turn_module
from app.services.model_dispatch.turn import TurnAllowance, current_turn, model_turn, turn_allowance


class Clock:
    now = 100.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(turn_module, "time", fake)
    return fake


def test_separate_turns_share_one_allowance(clock):
    with turn_allowance(TurnAllowance.lasting(60, max_attempts=2)) as allowance:
        for _ in range(2):
            with model_turn(30) as turn:
                turn.begin()
        assert allowance.spent()
        with model_turn(30) as turn, pytest.raises(TimeoutError):
            turn.begin()


def test_the_allowance_deadline_caps_a_later_turn(clock):
    with turn_allowance(TurnAllowance.lasting(60, max_attempts=9)) as allowance:
        clock.now += 50
        with model_turn(30) as turn:
            assert turn.remaining() == 10
            clock.now += 10
            assert allowance.expired()
            assert not turn.permits()


def test_a_nested_turn_only_tightens_the_open_one(clock):
    with model_turn(30, max_attempts=3) as outer:
        with model_turn(90, max_attempts=5) as inner:
            assert inner is outer
            assert (inner.remaining(), inner.max_attempts) == (30, 3)
    assert current_turn() is None


def test_a_possible_charge_stops_retries_and_settles_as_unknown(clock):
    with model_turn(30) as turn:
        turn.begin()
        attempt = turn.before_send()
        assert not turn.permits()
    assert turn.settlements == {attempt: "unknown"}
