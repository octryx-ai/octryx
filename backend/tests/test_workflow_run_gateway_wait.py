from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.services.devices.job_events import apply_event
from app.services.devices.job_offer import offer_body
from app.services.model_gateway.health import state as health_state
from app.services.provider_setup import bundled_litellm
from app.services.workflow_runs.octryx import gateway_wait
from app.services.workflow_runs.octryx.continuation_marker import CONTEXT_KEY
from app.services.workflow_runs.runtime_target.device_wait import REASON_MODEL_GATEWAY, resume_for_device
from app.time_utils import utc_now
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _jobs

pytestmark = pytest.mark.usefixtures("scripted_pool")

LITELLM = "http://litellm:4000"
ORIGIN = health_state.origin_of(LITELLM)


@pytest.fixture(autouse=True)
def bundled(monkeypatch):
    monkeypatch.setenv(bundled_litellm.URL_ENV, LITELLM)


def _down() -> None:
    health_state.record_probe(ORIGIN, ok=False, state="gateway_unreachable")


async def _gateway_failed(db, job) -> None:
    await apply_event(db, job, "job_accepted", {"turn_id": job.turn_id}, limits={})
    _down()  # LiteLLM went away mid-turn: the engine gave up on its connection
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "error",
                                                 "error": "codex_error_httpConnectionFailed"}, limits={})


def _due(run) -> None:
    waiting = run.node_state["waiting"]
    run.node_state = {**run.node_state, "waiting": {**waiting, "retry_after": (
        utc_now() - timedelta(seconds=1)).isoformat()}}


@pytest.mark.asyncio
async def test_a_phase_the_gateway_could_not_serve_waits_until_litellm_answers_then_runs_again(db):
    admin, device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    job.claude_session_id = "claude-work-pass"
    await _gateway_failed(db, job)
    waiting = run.node_state["waiting"]
    assert (run.status, waiting["reason"]) == ("waiting", REASON_MODEL_GATEWAY)
    assert "model gateway" in waiting["question"]

    _due(run)
    assert await resume_for_device(db, device.id) == []  # still down: the run keeps waiting

    health_state.record_probe(ORIGIN, ok=True)
    assert await resume_for_device(db, device.id) == [run.id]
    assert run.status == "running" and job.turn_count == 2
    assert offer_body(job, limits={})["resume_session_id"] == "claude-work-pass"


@pytest.mark.asyncio
async def test_an_outage_past_the_bound_pauses_the_run_with_its_reason(db):
    admin, device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    await _gateway_failed(db, job)
    assert run.status == "waiting"

    health_state.record_probe(ORIGIN, ok=True)
    _due(run)
    assert await resume_for_device(db, device.id) == [run.id]
    long_ago = (utc_now() - timedelta(seconds=gateway_wait.WAIT_LIMIT_SECONDS + 1)).isoformat()
    run.context = {**run.context, CONTEXT_KEY: {**run.context[CONTEXT_KEY], gateway_wait.GATEWAY_SINCE_KEY: long_ago}}
    await _gateway_failed(db, job)
    assert (run.status, run.pause_reason) == ("paused", "turn_failed")
    assert run.node_state["pause"]["code"] == gateway_wait.CODE_MODEL_GATEWAY_UNAVAILABLE
    assert "Admin › Models" in run.node_state["pause"]["message"]


@pytest.mark.asyncio
async def test_a_second_outage_within_the_bound_waits_again_instead_of_pausing(db):
    admin, device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    await _gateway_failed(db, job)
    health_state.record_probe(ORIGIN, ok=True)
    _due(run)
    assert await resume_for_device(db, device.id) == [run.id]
    await _gateway_failed(db, job)
    assert (run.status, run.node_state["waiting"]["reason"]) == ("waiting", REASON_MODEL_GATEWAY)


@pytest.mark.asyncio
async def test_a_run_whose_litellm_stays_down_pauses_at_the_bound(db):
    admin, device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    await _gateway_failed(db, job)
    _due(run)
    assert await resume_for_device(db, device.id) == [] and run.status == "waiting"  # within the bound it waits

    long_ago = (utc_now() - timedelta(seconds=gateway_wait.WAIT_LIMIT_SECONDS + 1)).isoformat()
    run.context = {**run.context, CONTEXT_KEY: {**run.context[CONTEXT_KEY], gateway_wait.GATEWAY_SINCE_KEY: long_ago}}
    assert await resume_for_device(db, device.id) == []
    assert (run.status, run.pause_reason) == ("paused", "turn_failed")
    assert run.node_state["pause"]["code"] == gateway_wait.CODE_MODEL_GATEWAY_UNAVAILABLE
    assert "waiting" not in run.node_state


@pytest.mark.asyncio
async def test_a_seat_timeout_takes_the_temporary_failure_retry_not_the_gateway_wait(db):
    from app.services.gateway_contract.agent import HEADER_GATEWAY_REASON, HEADER_GATEWAY_STATE
    from app.services.model_gateway.inbound.refusal_note import note_refusal
    from app.services.workflow_runs.runtime_target.device_wait import REASON_MODEL_RETRY

    admin, _device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    await apply_event(db, job, "job_accepted", {"turn_id": job.turn_id}, limits={})
    timeout = SimpleNamespace(status_code=504, headers={HEADER_GATEWAY_REASON: "upstream_timeout",
                                                        HEADER_GATEWAY_STATE: "gateway_timeout"})
    await note_refusal(job.session_id, timeout, route="seat")
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "error",
                                                 "result_text": "API Error: 504 upstream timeout"}, limits={})
    assert job.status_reason == "error"
    assert (run.status, run.node_state["waiting"]["reason"]) == ("waiting", REASON_MODEL_RETRY)
