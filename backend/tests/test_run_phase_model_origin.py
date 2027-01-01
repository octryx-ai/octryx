"""A phase's own model runs that phase only: the next one goes back to the model the thread had before."""

# ruff: noqa: F811  (the shared fixtures are imported, then requested by name)
from __future__ import annotations

import pytest

from app.models import WorkflowRun
from app.services.devices.job_events import apply_event
from app.services.devices.model_origin import (
    DEFAULT,
    EXPLICIT,
    PHASE,
    model_fields,
    model_origin,
    requested_target,
    without_phase_model,
)
from app.services.workflow_runs.octryx.model_provenance import inherited_target, is_chosen_model
from app.services.workflow_runs.octryx.run_turn import _switch_to_governed
from app.services.workflow_runs.octryx.seat_models import run_start_model
from app.services.workflow_runs.runtime_target.target import stored_target, with_target
from app.services.workflow_runs.triage_routing import _follow_up_target
from tests.phase_seat_models_support import HAIKU, OPUS, seat_admitted  # noqa: F401 - fixture
from tests.phase_sessions_models_support import _events, _seat_run, _with_phase
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_run_model_origin import SEEN, _thread_model, admitting  # noqa: F401 - fixture
from tests.workflow_run_octryx_continuation_support import (  # noqa: F401 - autouse fixture: a clean device hub
    TWO_PHASES,
    _confirm,
    _device_run,
    _hub,
    _jobs,
    _reenter,
)

pytestmark = pytest.mark.usefixtures("scripted_pool")

SONNET = "claude-sonnet-5-5"


async def _next_phase(db, run, thread):
    [job] = await _jobs(db, thread)
    turn = job.turn_id
    await apply_event(db, job, "job_accepted", {"turn_id": turn}, limits={})
    await _reenter(db, run, "more")
    await apply_event(db, job, "turn_finished", {"turn_id": turn, "status": "success"}, limits={})
    [job] = await _jobs(db, thread)
    assert job.turn_id != turn
    return job


def _target(thread) -> dict:
    return thread.metadata_["execution_target"]


@pytest.mark.asyncio
@pytest.mark.parametrize("origin, model, source", [
    (EXPLICIT, OPUS, "thread"), ("", OPUS, "thread"), (DEFAULT, HAIKU, "installation")])
async def test_a_seat_phase_model_ends_with_its_phase(db, seat_admitted, origin, model, source):
    seat_admitted["models"] |= {SONNET}
    definition = _with_phase(_with_phase(TWO_PHASES, "work", model=SONNET), "more", model_class="implement")
    admin, thread, run = await _seat_run(db, definition)
    _thread_model(thread, OPUS, origin)
    await _confirm(db, run, admin)
    assert (_target(thread)["model"], model_origin(_target(thread))) == (SONNET, PHASE)
    job = await _next_phase(db, run, thread)
    chosen = (await _events(db, run, "run_turn_model"))[-1]
    assert (job.turn_model, chosen.detail["source"], chosen.node_id) == (model, source, "more")
    assert model_origin(_target(thread)) == origin


@pytest.mark.asyncio
@pytest.mark.parametrize("before, origin", [(OPUS, EXPLICIT), ("", "")])
async def test_a_governed_phase_model_ends_with_its_phase(db, seat_admitted, monkeypatch, before, origin):
    from app.services.workflow_runs.octryx import turn_settings

    async def default(*_a, **_k):
        return HAIKU

    monkeypatch.setattr(turn_settings, "_run_turn_model", default)
    seat_admitted["models"] |= {SONNET}
    admin, _device, thread, run = await _device_run(db, definition=_with_phase(TWO_PHASES, "work", model=SONNET))
    _thread_model(thread, before, origin)
    await _confirm(db, run, admin)
    assert (_target(thread)["model"], model_origin(_target(thread))) == (SONNET, PHASE)
    job = await _next_phase(db, run, thread)
    assert job.turn_model == (before or HAIKU)
    assert model_origin(_target(thread)) == (origin or DEFAULT)


@pytest.mark.asyncio
async def test_a_profile_switch_does_not_store_the_phase_model_on_the_run(db):
    _admin, thread, run = await _seat_run(db, TWO_PHASES)
    kept = {"model": OPUS, "origin": EXPLICIT}
    thread.metadata_ = {**thread.metadata_, "execution_target": {
        **_target(thread), **model_fields(HAIKU, origin=PHASE, kept=kept)}}
    await _switch_to_governed(db, run, thread, node_id="work")
    assert (stored_target(run)["model"], model_origin(stored_target(run))) == (OPUS, EXPLICIT)


def test_only_a_phase_model_is_undone():
    phased = {"kind": "device", **model_fields(HAIKU, origin=PHASE, kept={"model": OPUS, "origin": DEFAULT})}
    assert without_phase_model(phased) == {"kind": "device", **model_fields(OPUS, origin=DEFAULT)}
    assert without_phase_model({"kind": "device", **model_fields(HAIKU, origin=PHASE)}) == {
        "kind": "device", "model": ""}
    for origin in (EXPLICIT, DEFAULT, ""):
        target = {"kind": "device", **model_fields(HAIKU, origin=origin)}
        assert without_phase_model(target) == target


def test_a_phase_model_is_the_workflows_choice_for_its_turn_and_nobodys_request_later():
    phase = model_fields(HAIKU, origin=PHASE)
    assert is_chosen_model(WorkflowRun(context=SEEN), HAIKU, phase)
    assert model_origin(requested_target({"model": HAIKU}, phase)) == EXPLICIT


@pytest.mark.parametrize("stored, actor_id, origin", [
    ({"model": HAIKU}, None, DEFAULT), ({"model": HAIKU}, "user", EXPLICIT), ({"model": OPUS}, None, EXPLICIT),
    (model_fields(HAIKU, origin=EXPLICIT), None, EXPLICIT), (model_fields(HAIKU, origin=DEFAULT), "user", DEFAULT)])
def test_a_copied_run_target_keeps_what_its_run_read(stored, actor_id, origin):
    run = WorkflowRun(context=with_target(SEEN, {"kind": "device", **stored}, actor_id=actor_id))
    assert model_origin(inherited_target(run)) == origin
    assert bool(run_start_model(run)) is (origin == EXPLICIT)
    assert inherited_target(WorkflowRun(context={})) is None


@pytest.mark.asyncio
async def test_a_follow_up_run_does_not_promote_an_unlabelled_default(db, admitting):
    admin, _device, thread, run = await _device_run(db)
    run.context = with_target({**dict(run.context or {}), **SEEN}, {**_target(thread), "model": HAIKU}, actor_id=None)
    follow_up, refused = await _follow_up_target(db, run, admin)
    assert (refused, follow_up["model"], model_origin(follow_up)) == (None, HAIKU, DEFAULT)
