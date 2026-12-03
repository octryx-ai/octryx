"""An invoked Action's turn runs as whoever invoked it (an integration as its principal), never as the Action's owner;
a manual run keeps running as the owner."""

from __future__ import annotations

import pytest

from app.scheduler import TaskScheduler
from tests.devices.device_support import user_named
from tests.scripted_pool_support import (
    scripted_pool,  # noqa: F401 - fixture
    scripted_turns,  # noqa: F401 - fixture
)
from tests.support.agent_reply_contract_runtime_actions_support import _action, _session, _single_session

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_turns"), pytest.mark.usefixtures("scripted_pool")]


async def _ran_as(db, monkeypatch, task, *, trigger: str, started_by: str) -> str | None:
    import app.db as database_module

    seen: list[dict] = []

    async def fake_run_agent_for_task(db_, task_, prompt, *, on_session_ready=None, **kwargs):
        seen.append(kwargs)
        session = await _session(db_, kwargs.get("run_as_user_id") or task_.owner_id)
        if on_session_ready is not None:
            await on_session_ready(session)
        return session, {"session_id": session.id, "response": "Done."}

    scheduler = TaskScheduler()
    monkeypatch.setattr(database_module, "async_session_factory", lambda: _single_session(db))
    monkeypatch.setattr(scheduler, "_run_agent_for_task", fake_run_agent_for_task)
    payload = await scheduler.run_task_now(task.id, trigger_type=trigger, started_by=started_by)
    await scheduler._execute_task(task.id, task_run_id=payload["task_run_id"], trigger_type=trigger)
    [kwargs] = seen
    return kwargs.get("run_as_user_id")


async def test_an_invoked_action_runs_as_its_invoker_and_a_manual_run_as_its_owner(db, monkeypatch):
    task, _agent = await _action(db)
    principal = await user_named(db, "integration-principal-0001")
    assert await _ran_as(db, monkeypatch, task, trigger="invocation", started_by=principal.id) == principal.id
    assert await _ran_as(db, monkeypatch, task, trigger="manual", started_by=task.owner_id) is None
