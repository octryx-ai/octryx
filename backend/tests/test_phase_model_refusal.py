"""A phase's explicit model the Workspace refuses stops the run visibly; it never starts on the device default."""

# ruff: noqa: F811  (the shared ``seat_admitted`` fixture is imported, then requested by name)
from __future__ import annotations

import pytest

from app.services.devices.job_events import apply_event
from app.services.workflow_runs.octryx.continuation import continue_on_device
from app.services.workflow_runs.runtime_target.device_wait import resume_for_device
from app.services.workflow_runs.runtime_target.switch import change_runtime
from app.services.workflow_runs.states import WAITING_DEVICE
from tests.phase_seat_models_support import HAIKU, OPUS, seat_admitted  # noqa: F401 - fixture
from tests.phase_sessions_models_support import _events, _seat_run, _with_phase
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.workflow_run_octryx_continuation_support import (  # noqa: F401 - autouse fixture: a clean device hub
    DEFINITION,
    TWO_PHASES,
    _confirm,
    _device_run,
    _hub,
    _jobs,
    _reenter,
)

pytestmark = pytest.mark.usefixtures("scripted_pool")

REASON = "device_model_not_allowed"


async def _assert_refused(db, run, *, node_id: str, profile: str) -> None:
    waiting = run.node_state["waiting"]
    assert (run.status, run.waiting_kind) == ("waiting", WAITING_DEVICE)
    assert (waiting["reason"], waiting["refused"]) == (REASON, True)
    marker = run.context["device_continuation"]
    assert (marker["node_id"], marker["state"], marker["reason"]) == (node_id, "refused", REASON)
    [event] = await _events(db, run, "run_turn_model_refused")
    assert (event.node_id, event.detail) == (node_id, {"model": HAIKU, "profile": profile})


@pytest.mark.asyncio
async def test_the_real_model_policy_refuses_the_phase_model_and_nothing_starts(db):
    admin, _device, thread, run = await _device_run(db, definition=_with_phase(DEFINITION, "work", model=HAIKU))
    await _confirm(db, run, admin)
    assert await _jobs(db, thread) == []
    await _assert_refused(db, run, node_id="work", profile="governed")


@pytest.mark.asyncio
async def test_a_refused_model_stays_refused_until_a_person_continues_the_run(db, seat_admitted):
    seat_admitted["models"] = {"", OPUS}
    admin, _device, thread, run = await _device_run(db, definition=_with_phase(DEFINITION, "work", model=HAIKU))
    target = dict(thread.metadata_["execution_target"])
    await _confirm(db, run, admin)
    await _assert_refused(db, run, node_id="work", profile="governed")

    # Neither a late report nor the device's channel starts the turn on another model.
    assert await continue_on_device(db, run) is None
    assert await resume_for_device(db, target["device_id"]) == []
    assert await _jobs(db, thread) == []

    seat_admitted["models"] |= {HAIKU}
    await change_runtime(db, run, user=admin, raw=target)
    [job] = await _jobs(db, thread)
    assert (run.status, job.profile, job.turn_model, job.status) == ("running", "governed", HAIKU, "offered")


@pytest.mark.asyncio
async def test_the_next_phases_refused_model_never_continues_on_the_default(db, seat_admitted):
    seat_admitted["models"] = {"", OPUS}
    admin, thread, run = await _seat_run(db, _with_phase(TWO_PHASES, "more", model=HAIKU))
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    first_turn = job.turn_id
    await apply_event(db, job, "job_accepted", {"turn_id": first_turn}, limits={})
    await _reenter(db, run, "more")
    await apply_event(db, job, "turn_finished", {"turn_id": first_turn, "status": "success"}, limits={})
    [job] = await _jobs(db, thread)
    assert (job.turn_id, job.turn_model, job.turn_count) == (first_turn, OPUS, 1)
    await _assert_refused(db, run, node_id="more", profile="seat")


@pytest.mark.asyncio
async def test_a_refused_class_default_is_no_explicit_model_and_still_uses_the_device_default(db, seat_admitted):
    seat_admitted["models"] = {""}
    admin, thread, run = await _seat_run(db, _with_phase(DEFINITION, "work", model_class="implement"))
    thread.metadata_ = {**thread.metadata_, "execution_target": {**thread.metadata_["execution_target"], "model": ""}}
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    assert (run.status, job.turn_model or "", job.status) == ("running", "", "offered")
    [event] = await _events(db, run, "run_turn_model_refused")
    assert event.detail == {"model": HAIKU, "profile": "seat"}
