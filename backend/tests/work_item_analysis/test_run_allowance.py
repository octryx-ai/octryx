"""The model steps of one analysis share a deadline and a finite number of attempts; each request settles alone."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.models import UsageEvent, WorkItemAnalysis
from app.services.gateway_contract.errors import gateway_transport_error
from app.services.model_dispatch import turn as turn_module
from app.services.model_dispatch.turn import MAX_MODEL_ATTEMPTS, TurnAllowance, current_turn, model_turn, turn_allowance
from app.services.work_item_analysis import governed_run
from app.services.work_item_analysis.run_allowance import analysis_allowance
from app.services.work_item_analysis.runner import analyze_work_item
from app.tools.registry import TOOL_REGISTRY
from tests.work_item_analysis.support import GATEWAY_RUNTIME, analysis, final, seed_env, tool_call


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(turn_module, "time", fake)
    return fake


# Serves the script; a target named in ``down`` never opens its connection, so its attempt costs nothing.
class Wire:
    def __init__(self, script: list[dict[str, Any]], *, down: tuple[str, ...] = ()) -> None:
        self.script, self.down = list(script), down
        self.sends: list[SimpleNamespace] = []

    def __call__(self, *, provider_name: str = "", **_kwargs: Any) -> Any:
        wire = self

        class _Provider:
            async def chat(self, **_ignored: Any) -> dict[str, Any]:
                turn = current_turn()
                attempt_id = turn.before_send()
                wire.sends.append(SimpleNamespace(turn=turn, attempt_id=attempt_id, deadline=turn.deadline))
                if provider_name in wire.down:
                    turn.record_outcome(attempt_id, possible_charge=False)
                    raise gateway_transport_error(httpx.ConnectError("down"))
                return dict(wire.script.pop(0))

            async def close(self) -> None:
                return None

        return _Provider()


def options(wire: Wire, *targets: str) -> dict[str, Any]:
    async def resolve(_db, *, requires_tools: bool) -> list[dict[str, Any]]:
        return [{**GATEWAY_RUNTIME, "provider_name": name, "target_id": name, "priority": index,
                 "max_runtime_retries": 0} for index, name in enumerate(targets, 1)]

    return {"get_provider": wire, "resolve_runtimes": resolve}


def searches(count: int) -> list[dict[str, Any]]:
    return [tool_call("knowledge_search", {"query": f"q{index}"}, f"call-{index}") for index in range(count)]


async def usage_ids(db, answer: dict[str, Any]) -> set[str]:
    row = await db.get(WorkItemAnalysis, answer["id"])
    return set((await db.scalars(select(UsageEvent.id).where(UsageEvent.session_id == row.session_id))).all())


def test_turns_share_the_allowance_and_settle_on_their_own(clock):
    allowance = TurnAllowance(deadline=clock.now + 100, max_attempts=3)
    turns = []
    for _ in range(2):
        with turn_allowance(allowance), model_turn(80) as turn:
            turns.append((turn, turn.deadline))
            turn.begin()
            turn.before_send()
            turn.finish("served")
        clock.now += 60
    (first, first_deadline), (second, second_deadline) = turns
    assert (first_deadline, second_deadline) == (1080.0, 1100.0)  # its own bound, then what the run has left
    assert first.turn_id != second.turn_id and (first.attempts, second.attempts) == (1, 1)
    assert set(first.settlements).isdisjoint(second.settlements)
    assert list(second.settlements.values()) == ["served"]
    clock.now = 1000.0
    with turn_allowance(allowance), model_turn(80) as third:
        third.begin()
        third.finish("not_served")
        assert not third.permits()
        with pytest.raises(TimeoutError):
            third.begin()
    assert allowance.attempts == 3


def test_a_nested_client_retry_counts_against_the_allowance(clock):
    allowance = TurnAllowance(deadline=clock.now + 100, max_attempts=2)
    with turn_allowance(allowance), model_turn(80) as turn:
        turn.begin()
        for _ in range(2):
            turn.record_outcome(turn.before_send(), possible_charge=False)
        with pytest.raises(TimeoutError):
            turn.before_send()
    assert allowance.attempts == 2


def test_a_turn_outside_an_allowance_keeps_its_own_bounds(clock):
    with turn_allowance(TurnAllowance(deadline=clock.now, max_attempts=0)):
        pass
    with model_turn(80) as turn:
        assert (turn.deadline, turn.max_attempts, turn.allowance) == (1080.0, MAX_MODEL_ATTEMPTS, None)
        for _ in range(MAX_MODEL_ATTEMPTS):
            turn.begin()
        assert not turn.permits()


async def test_retries_of_all_steps_draw_on_one_finite_allowance(db, monkeypatch):
    monkeypatch.setattr(governed_run, "REQUEST_LIMIT", 7)
    env = await seed_env(db, monkeypatch)
    wire = Wire(searches(7), down=("dead",))
    answer = await analyze_work_item(db, item=env.item, user=env.user, **options(wire, "dead", "alive"))
    assert (answer["status"], answer["error_code"]) == ("failed", "analysis_attempts_exhausted")
    # Seven requests and the spare attempts of one turn; every request needed two.
    assert len(wire.sends) == 7 + MAX_MODEL_ATTEMPTS - 1
    assert len({send.turn.turn_id for send in wire.sends}) == 6
    assert await usage_ids(db, answer) == {send.attempt_id for send in wire.sends[1::2]}


async def test_time_spent_in_tools_counts_against_the_shared_deadline(db, monkeypatch, clock):
    env = await seed_env(db, monkeypatch)
    allowed = analysis_allowance(governed_run.REQUEST_LIMIT).deadline - clock.now

    async def slow(_params, _context):
        clock.now += allowed - 10
        return {"results": []}

    monkeypatch.setattr(TOOL_REGISTRY["knowledge_search"], "execute", slow)
    wire = Wire([*searches(2), final(analysis())])
    started = clock.now
    answer = await analyze_work_item(db, item=env.item, user=env.user, **options(wire, "alive"))
    assert (answer["status"], answer["error_code"]) == ("failed", "analysis_deadline_reached")
    assert [send.deadline for send in wire.sends][1] == started + allowed
    assert len(wire.sends) == 2
    assert await usage_ids(db, answer) == {send.attempt_id for send in wire.sends}


async def test_no_further_tool_runs_after_the_deadline(db, monkeypatch, clock):
    env = await seed_env(db, monkeypatch)
    ran = []

    async def slow(params, _context):
        ran.append(params)
        clock.now = analysis_allowance(governed_run.REQUEST_LIMIT).deadline
        return {"results": []}

    monkeypatch.setattr(TOOL_REGISTRY["knowledge_search"], "execute", slow)
    first, second = searches(2)
    both = {**first, "tool_calls": [*first["tool_calls"], *second["tool_calls"]]}
    answer = await analyze_work_item(db, item=env.item, user=env.user, **options(Wire([both]), "alive"))
    assert answer["error_code"] == "analysis_deadline_reached" and len(ran) == 1


async def test_the_request_limit_is_still_reachable_without_retries(db, monkeypatch):
    env = await seed_env(db, monkeypatch)
    wire = Wire([*searches(governed_run.REQUEST_LIMIT - 1), final("not json")])
    answer = await analyze_work_item(db, item=env.item, user=env.user, **options(wire, "alive"))
    assert answer["error_code"] == "analysis_not_json"  # the last permitted request was served
    assert len(wire.sends) == governed_run.REQUEST_LIMIT
