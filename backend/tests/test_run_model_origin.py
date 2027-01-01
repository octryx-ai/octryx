"""A run tells a chosen model from a copied default, also when both are the same model."""

# ruff: noqa: F811  (the shared fixtures are imported, then requested by name)
from __future__ import annotations

import types

import pytest

from app.models import Session, UserDevice, WorkflowRun
from app.services.devices import chat_turn, device_models, device_policy
from app.services.devices.dispatch_gate import DispatchDecision
from app.services.devices.model_origin import DEFAULT, EXPLICIT, model_fields, model_origin
from app.services.workflow_runs.octryx.model_provenance import is_chosen_model
from app.services.workflow_runs.octryx.run_turn import _switch_to_governed
from app.services.workflow_runs.octryx.seat_models import run_start_model
from app.services.workflow_runs.runtime_target import target as target_module
from app.services.workflow_runs.runtime_target.switch import _keeping_model
from app.services.workflow_runs.runtime_target.target import apply_to_thread, stored_target, with_target
from app.services.workflow_runs.triage_routing import _follow_up_target
from tests.phase_seat_models_support import HAIKU, OPUS, seat_admitted  # noqa: F401 - fixture
from tests.phase_sessions_models_support import _events, _seat_run, _with_phase
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.workflow_run_octryx_continuation_support import (  # noqa: F401 - autouse fixture: a clean device hub
    DEFINITION,
    FOLDER,
    _confirm,
    _device_run,
    _hub,
    _jobs,
)

pytestmark = pytest.mark.usefixtures("scripted_pool")

SEEN = {"seat_model": {"earlier": [HAIKU, "installation", "implement"]}}


def _run(actor_id=None, seen=SEEN, **target) -> WorkflowRun:
    return WorkflowRun(context=with_target(seen, {"kind": "device", **target}, actor_id=actor_id))


def _thread_model(thread, model: str, origin: str = "") -> None:
    target = {key: value for key, value in thread.metadata_["execution_target"].items() if key != "model_origin"}
    thread.metadata_ = {**thread.metadata_, "execution_target": {**target, **model_fields(model, origin=origin)}}


@pytest.fixture
def admitting(monkeypatch):
    async def allowed(*_a, **_k):
        return DispatchDecision(True)

    async def admits(*_a, model: str = "", **_k):
        return model, None

    async def default(*_a, **_k):
        return "company-small"

    monkeypatch.setattr(device_policy, "device_run_decision", allowed)
    monkeypatch.setattr(device_models, "admitted_device_model", admits)
    monkeypatch.setattr(chat_turn, "pool_default_model", default)


def test_a_copied_default_is_no_run_start_choice():
    assert run_start_model(_run("user", **model_fields(HAIKU, origin=DEFAULT))) == ""
    assert run_start_model(_run("user", model=HAIKU, model_default=True)) == ""
    assert run_start_model(_run(None, model=HAIKU)) == ""
    assert run_start_model(_run(None, **model_fields(HAIKU, origin=EXPLICIT))) == HAIKU


def test_historical_targets_without_an_origin_read_as_before():
    assert run_start_model(_run("user", model=HAIKU)) == HAIKU
    assert run_start_model(_run(None, model=OPUS)) == OPUS
    assert is_chosen_model(_run("user", model=HAIKU), HAIKU)
    assert not is_chosen_model(_run(None, model=HAIKU), HAIKU)


def test_an_explicit_model_equal_to_a_default_is_a_choice():
    explicit = model_fields(HAIKU, origin=EXPLICIT)
    assert is_chosen_model(_run(None, **explicit), HAIKU)
    assert is_chosen_model(WorkflowRun(context=SEEN), HAIKU, explicit)
    assert not is_chosen_model(WorkflowRun(context={}), HAIKU, model_fields(HAIKU, origin=DEFAULT))
    assert is_chosen_model(_run("user", model=HAIKU), HAIKU, model_fields(HAIKU, origin=DEFAULT))


@pytest.mark.asyncio
@pytest.mark.parametrize("origin, source", [(EXPLICIT, "thread"), (DEFAULT, "installation"), ("", "installation")])
async def test_the_threads_origin_decides_over_an_equal_class_default(db, seat_admitted, origin, source):
    admin, thread, run = await _seat_run(db, _with_phase(DEFINITION, "work", model_class="implement"))
    _thread_model(thread, HAIKU, origin)
    run.context = {**dict(run.context or {}), **SEEN}
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    [event] = await _events(db, run, "run_turn_model")
    assert (job.turn_model, event.detail["source"]) == (HAIKU, source)
    await db.refresh(thread)
    assert model_origin(thread.metadata_["execution_target"]) == (EXPLICIT if origin == EXPLICIT else DEFAULT)


@pytest.mark.asyncio
async def test_a_default_an_earlier_run_left_on_the_thread_is_no_choice_of_the_next_run(db, seat_admitted):
    admin, thread, run = await _seat_run(db, _with_phase(DEFINITION, "work", model_class="implement"))
    _thread_model(thread, OPUS, DEFAULT)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    [event] = await _events(db, run, "run_turn_model")
    assert (job.turn_model, event.detail["source"]) == (HAIKU, "installation")


@pytest.mark.asyncio
async def test_a_refused_explicit_model_equal_to_a_class_default_waits(db, seat_admitted):
    seat_admitted["models"] = {""}
    admin, thread, run = await _seat_run(db, _with_phase(DEFINITION, "work", model_class="implement"))
    _thread_model(thread, HAIKU, EXPLICIT)
    run.context = {**dict(run.context or {}), **SEEN}
    await _confirm(db, run, admin)
    assert await _jobs(db, thread) == []
    assert (run.status, run.node_state["waiting"]["reason"]) == ("waiting", "device_model_not_allowed")


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", [EXPLICIT, DEFAULT])
async def test_a_profile_switch_keeps_the_origin(db, origin):
    _admin, thread, run = await _seat_run(db, DEFINITION)
    run.context = with_target(run.context, {**(stored_target(run) or {}), "kind": "device",
                                            **model_fields(OPUS, origin=origin)}, actor_id="user")
    target = await _switch_to_governed(db, run, thread, node_id="work")
    assert model_origin(target) == model_origin(stored_target(run)) == origin
    assert bool(run_start_model(run)) is (origin == EXPLICIT)


@pytest.mark.parametrize("origin", [EXPLICIT, DEFAULT, ""])
def test_a_switch_of_the_runtime_and_a_new_thread_keep_the_origin(origin):
    stored = {"kind": "device", "device_id": "d1", "folder": FOLDER, "profile": "seat",
              **model_fields(HAIKU, origin=origin)}
    kept = _keeping_model({"kind": "device", "device_id": "d2", "folder": FOLDER}, stored)
    thread = Session(metadata_={})
    apply_to_thread(thread, stored)
    assert (kept["model"], model_origin(kept)) == (HAIKU, origin)
    assert model_origin(thread.metadata_["execution_target"]) == origin


@pytest.mark.asyncio
@pytest.mark.parametrize("stored, origin", [
    (model_fields(HAIKU, origin=DEFAULT), DEFAULT), ({"model": HAIKU, "model_default": True}, DEFAULT),
    (model_fields(HAIKU, origin=EXPLICIT), EXPLICIT), ({"model": HAIKU}, EXPLICIT)])
async def test_a_child_and_a_follow_up_run_take_over_the_origin(db, admitting, stored, origin):
    admin, _device, thread, run = await _device_run(db)
    parent = {**thread.metadata_["execution_target"], **stored}
    run.context = with_target(run.context, parent, actor_id=admin.id)
    follow_up, refused = await _follow_up_target(db, run, admin)
    assert refused is None
    for raw in (stored_target(run), follow_up):
        child = await target_module.validate_target(db, user=admin, project_id=run.project_id, raw=raw)
        assert (child["model"], model_origin(child)) == (HAIKU, origin)


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", ["", "company-small"])
async def test_a_server_run_tells_the_pools_default_from_the_same_model_asked_for(db, monkeypatch, admitting, asked):
    from app.services.devices.runner_pool import PoolChoice

    admin, device, _thread, run = await _device_run(db)
    row = await db.get(UserDevice, device.id)

    async def runner(*_a, **_k):
        return PoolChoice(row, FOLDER)

    monkeypatch.setattr(target_module, "resolve_runner", runner)
    target = await target_module.validate_target(db, user=admin, project_id=run.project_id,
                                                 raw={
        "kind": "device", "device_id": target_module.POOL_DEVICE_ID, "model": asked})
    assert (target["model"], model_origin(target)) == ("company-small", EXPLICIT if asked else DEFAULT)
    chosen = types.SimpleNamespace(context=with_target({}, target, actor_id=admin.id))
    assert run_start_model(chosen) == asked
