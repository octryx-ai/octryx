"""Device delivery and workflow continuation have distinct retry boundaries."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.runtime_lifecycle import get_platform_runtime
from app.services.devices import job_events
from app.services.session_execution.host import SessionHost
from app.services.workflow_runs import device_events
from app.services.workflow_runs.octryx import continuation
from app.services.workflow_runs.teamwork import coordinator


@pytest.mark.parametrize("stalled", [False, True])
async def test_stall_settles_the_phase_without_waking_the_board(monkeypatch, stalled):
    runtime = get_platform_runtime()
    assert runtime.device_workflows is device_events
    db = object()
    job = SimpleNamespace(session_id="thread")
    calls = []

    async def settle(connection, session_id, **kwargs):
        assert (connection, session_id, kwargs["ended"]) == (db, job.session_id, job)
        assert kwargs["failure"] == "failure"
        calls.append("phase")

    async def wake(connection, session_id):
        assert (connection, session_id) == (db, job.session_id)
        calls.append("board")

    monkeypatch.setattr(continuation, "continue_after_device_turn", settle)
    monkeypatch.setattr(coordinator, "main_turn_ended", wake)
    await runtime.device_workflows.turn_ended(db, job, failure="failure", stalled=stalled)
    assert calls == (["phase"] if stalled else ["phase", "board"])


async def test_a_failed_continuation_does_not_publish_a_finished_child(monkeypatch):
    runtime = get_platform_runtime()
    children = AsyncMock()
    sessions = SessionHost(runtime.sessions.messages, children, runtime.sessions.handovers)
    workflows = AsyncMock()
    workflows.turn_ended.side_effect = RuntimeError("continuation failed")
    monkeypatch.setattr(runtime, "sessions", sessions)
    monkeypatch.setattr(runtime, "device_workflows", workflows)
    db = AsyncMock()
    job = SimpleNamespace(session_id="thread")
    with pytest.raises(RuntimeError, match="continuation failed"):
        await job_events._continue_run(db, job, said="answer")
    db.flush.assert_awaited_once()
    workflows.turn_ended.assert_awaited_once_with(
        db, job, failure=None, said="answer", rejected=False, seat_rate_limits=None)
    children.child_turn_ended.assert_not_awaited()
