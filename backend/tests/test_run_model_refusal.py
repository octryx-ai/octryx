"""A model a person chose at run start or on the thread never turns into the device default when it is refused."""

# ruff: noqa: F811  (the shared fixtures are imported, then requested by name)
from __future__ import annotations

import pytest

from app.models import Session, UserDevice
from app.services.devices import chat_turn
from app.services.devices.job_events import apply_event
from app.services.workflow_runs.octryx.run_turn import EVENT_PROFILE_GOVERNED
from app.services.workflow_runs.runtime_target import target as target_module
from app.services.workflow_runs.runtime_target.target import with_target
from app.services.workflow_runs.teamwork import device_work_state
from app.services.workflow_runs.teamwork.device_items import DeviceExecutor
from tests.phase_seat_models_support import HAIKU, OPUS, seat_admitted  # noqa: F401 - fixture
from tests.phase_sessions_models_support import _events, _seat_run
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.teamwork_device_support import BRANCH, FOLDER, ITEMS, _run, scheduler  # noqa: F401 - fixture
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
GOVERNED_DEFAULT = "gemma-4-31b"


def _choose(run, thread, admin, model: str, *, at_start: bool) -> None:
    target = {**thread.metadata_["execution_target"], "model": model}
    thread.metadata_ = {**thread.metadata_, "execution_target": target}
    if at_start:  # a run start stores its target on the run and on the thread
        run.context = with_target(run.context, target, actor_id=admin.id)


async def _start(db, *, profile: str, model: str, at_start: bool):
    if profile == "seat":
        admin, thread, run = await _seat_run(db, DEFINITION)
    else:
        admin, _device, thread, run = await _device_run(db)
    _choose(run, thread, admin, model, at_start=at_start)
    await _confirm(db, run, admin)
    return thread, run


@pytest.mark.asyncio
@pytest.mark.parametrize("at_start", [True, False], ids=["run_start", "thread"])
@pytest.mark.parametrize("profile", ["seat", "governed"])
async def test_a_refused_choice_waits_and_starts_nothing(db, seat_admitted, profile, at_start):
    seat_admitted["models"] = {"", HAIKU, GOVERNED_DEFAULT}
    thread, run = await _start(db, profile=profile, model=OPUS, at_start=at_start)
    assert await _jobs(db, thread) == []
    assert (run.status, run.node_state["waiting"]["reason"], run.node_state["waiting"]["refused"]) == (
        "waiting", REASON, True)
    [event] = await _events(db, run, "run_turn_model_refused")
    assert event.detail == {"model": OPUS, "profile": profile}


@pytest.mark.asyncio
@pytest.mark.parametrize("profile", ["seat", "governed"])
async def test_an_admitted_choice_runs_as_chosen(db, seat_admitted, profile):
    thread, run = await _start(db, profile=profile, model=OPUS, at_start=False)
    [job] = await _jobs(db, thread)
    assert (run.status, job.profile, job.turn_model) == ("running", profile, OPUS)
    assert await _events(db, run, "run_turn_model_refused") == []


@pytest.mark.asyncio
async def test_a_choice_the_governed_profile_refuses_stops_after_the_seat_is_refused(db, seat_admitted, monkeypatch):
    from app.services.devices.dispatch_gate import DispatchDecision

    async def dispatch(*_a, profile: str = "", **_k):
        return DispatchDecision(True) if profile == "governed" else DispatchDecision(
            False, "denied", "content_requires_governed")

    monkeypatch.setattr(chat_turn, "check_device_dispatch", dispatch)
    seat_admitted["models"] = {"", GOVERNED_DEFAULT}
    thread, run = await _start(db, profile="seat", model=OPUS, at_start=True)
    assert await _jobs(db, thread) == []
    assert (run.status, run.node_state["waiting"]["reason"]) == ("waiting", REASON)
    assert len(await _events(db, run, EVENT_PROFILE_GOVERNED)) == 1


@pytest.mark.asyncio
async def test_without_a_choice_a_refused_governed_default_still_uses_the_device_default(db, seat_admitted):
    seat_admitted["models"] = {""}
    thread, run = await _start(db, profile="governed", model="", at_start=True)
    [job] = await _jobs(db, thread)
    assert (run.status, job.turn_model or "") == ("running", "")
    assert len(await _events(db, run, "run_turn_model_refused")) == 1


@pytest.mark.asyncio
async def test_a_governed_default_an_earlier_phase_wrote_onto_the_thread_is_no_ones_choice(db, seat_admitted):
    seat_admitted["models"] = {"", GOVERNED_DEFAULT}
    admin, _device, thread, run = await _device_run(db, definition=TWO_PHASES)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    first_turn = job.turn_id
    assert thread.metadata_["execution_target"]["model"] == job.turn_model == GOVERNED_DEFAULT
    seat_admitted["models"] = {""}
    await apply_event(db, job, "job_accepted", {"turn_id": first_turn}, limits={})
    await _reenter(db, run, "more")
    await apply_event(db, job, "turn_finished", {"turn_id": first_turn, "status": "success"}, limits={})
    [job] = await _jobs(db, thread)
    assert (run.status, job.turn_count, job.turn_model or "") == ("running", 2, "")
    assert job.turn_id != first_turn


@pytest.mark.asyncio
@pytest.mark.parametrize("admitted_models, status", [({"", HAIKU}, "pending"), ({"", OPUS}, "running")])
async def test_an_item_without_a_model_never_replaces_the_threads_choice(db, scheduler, seat_admitted,
                                                                         admitted_models, status):
    seat_admitted["models"] = admitted_models
    admin, _device, thread, run = await _run(db)
    _choose(run, thread, admin, OPUS, at_start=False)
    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 1, "branched": {
        "ui": {"folder": f"{FOLDER}/.octryx-items/ui", "branch": f"{BRANCH}--ui", "head": "b" * 40}}}}
    started = await DeviceExecutor(slots=4).start(db, run, ITEMS["ui"])
    assert started["status"] == status
    jobs = await _jobs(db, await db.get(Session, started["session_id"]))
    if status == "pending":
        assert started["refused"] == f"device_turn_refused: {REASON}" and jobs == []
    else:
        assert [job.turn_model for job in jobs] == [OPUS]


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", ["", "company-large"])
async def test_the_pools_own_model_is_marked_as_a_default_and_a_requested_one_is_not(db, monkeypatch, asked):
    from app.services.devices import device_models, device_policy
    from app.services.devices.dispatch_gate import DispatchDecision
    from app.services.devices.runner_pool import PoolChoice
    from app.services.workflow_runs.octryx.model_provenance import is_chosen_model

    admin, device, _thread, run = await _device_run(db)
    row = await db.get(UserDevice, device.id)

    async def runner(*_a, **_k):
        return PoolChoice(row, FOLDER)

    async def default(*_a, **_k):
        return "company-small"

    async def allowed(*_a, **_k):
        return DispatchDecision(True)

    async def admits(*_a, model: str = "", **_k):
        return model, None

    monkeypatch.setattr(target_module, "resolve_runner", runner)
    monkeypatch.setattr(chat_turn, "pool_default_model", default)
    monkeypatch.setattr(device_policy, "device_run_decision", allowed)
    monkeypatch.setattr(device_models, "admitted_device_model", admits)
    target = await target_module.validate_target(db, user=admin, project_id=run.project_id, raw={
        "kind": "device", "device_id": target_module.POOL_DEVICE_ID, "model": asked})
    assert target["model"] == (asked or "company-small")
    run.context = with_target(run.context, target, actor_id=admin.id)
    assert is_chosen_model(run, target["model"]) is bool(asked)


def test_a_class_default_copied_into_the_runs_target_by_a_profile_switch_is_no_choice():
    from app.models import WorkflowRun
    from app.services.workflow_runs.octryx.model_provenance import is_chosen_model

    seen = {"seat_model": {"earlier": [HAIKU, "installation", "implement"]}}
    target = {"kind": "device", "model": HAIKU}
    assert not is_chosen_model(WorkflowRun(context=with_target(seen, target, actor_id=None)), HAIKU)
    assert is_chosen_model(WorkflowRun(context=with_target(seen, target, actor_id="user")), HAIKU)
    assert is_chosen_model(WorkflowRun(context=seen), OPUS)
