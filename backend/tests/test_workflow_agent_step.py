"""Every agent turn of a workflow goes through one step contract, and one pass of a node has one executor."""

import ast
from pathlib import Path

import pytest

from app.db import core as db_core
from app.models import WorkflowRun
from app.services.session import message_dispatch
from app.services.session_contracts.turn_refusals import TurnRefusal, TurnRefusalState
from app.services.workflow_runs import server_continuation as server
from app.services.workflow_runs.octryx.continuation_marker import CONTEXT_KEY as DEVICE_KEY
from app.services.workflow_runs.runtime_target import adapter, server_adapter
from app.services.workflow_runs.runtime_target.switch import change_runtime
from tests.devices.test_agent_runtime_pool import _runner, _runners_on  # noqa: F401
from tests.own_session_support import own_sessions  # noqa: F401 - used by name
from tests.test_workflow_server_dispatch_recovery import _start, pending  # noqa: F401
from tests.test_workflow_turn_ownership import _pending_server_run
from tests.workflow_run_octryx_continuation_support import FOLDER, _confirm, _device_run, _hub, _jobs  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("own_sessions")]


def _on(device) -> dict:
    return {"kind": "device", "device_id": device.id, "folder": FOLDER, "profile": "governed"}


@pytest.fixture
def steps(monkeypatch) -> list:
    seen, real = [], adapter.execute

    async def execute(step, executor, **attempt):
        seen.append((step, type(executor).__name__))
        return await real(step, executor, **attempt)

    for module in (adapter, server_adapter):
        monkeypatch.setattr(module, "execute", execute)
    return seen


@pytest.fixture
async def server_run(client, db):
    runner, _ = await _runner(client, db)
    runner.engines = ["codex"]
    return await _pending_server_run(db)


def _assert_only_the_device_drives(run, jobs, device) -> None:
    assert [job.device_id for job in jobs] == [device.id]
    assert run.status == "running" and server.CONTEXT_KEY not in run.context
    assert run.context[DEVICE_KEY]["state"] == "started" and run.context[DEVICE_KEY]["job_id"] == jobs[0].id


async def test_a_device_phase_runs_as_one_agent_step(db, steps):
    admin, _, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    # Other committed runs can be resumed by the same device sweep. Count every attempt of this run.
    attempts = [(step, executor) for step, executor in steps if step.run_id == run.id]
    assert len(set(attempts)) == 1, attempts
    step, executor = attempts[0]
    assert (step.run_id, step.node_id, step.entry, step.session_id) == (
        run.id, "work", run.node_state["entry"], thread.id)
    [job] = await _jobs(db, thread)
    assert executor == "RunnerRuntime" and job.turn_count == 1


async def test_a_server_phase_runs_as_one_agent_step(db, pending, steps):  # noqa: F811
    _, thread, run = pending
    for _ in range(2):
        await _start(db, thread, run)
    [(step, executor)] = steps
    assert (step.run_id, step.node_id, step.entry, step.session_id) == (run.id, "work", 2, thread.id)
    assert executor == "ServerRuntime" and len(await _jobs(db, thread)) == 1


async def test_a_refused_model_is_a_second_attempt_of_the_same_step(db, pending, steps, monkeypatch):  # noqa: F811
    _, thread, run = pending
    real = message_dispatch.send_session_message

    async def refuse_model(*args, runtime_target_id=None, **kwargs):
        if runtime_target_id:
            return TurnRefusal(TurnRefusalState.RUNTIME_NOT_ALLOWED, "not allowed")
        return await real(*args, runtime_target_id=runtime_target_id, **kwargs)

    async def target(*_args):
        return "phase-model"

    monkeypatch.setattr(message_dispatch, "send_session_message", refuse_model)
    monkeypatch.setattr(server, "phase_runtime_target_id", target)
    await _start(db, thread, run)
    assert len(steps) == 2 and steps[0] == steps[1]
    assert run.status == "running" and len(await _jobs(db, thread)) == 1


async def test_a_pending_server_turn_is_dropped_once_a_device_took_the_step(db, server_run):
    admin, device, thread, run = server_run
    await change_runtime(db, run, user=admin, raw=_on(device))
    await db.commit()
    await _start(db, thread, run)
    _assert_only_the_device_drives(run, await _jobs(db, thread), device)


async def test_a_server_claim_in_flight_loses_the_step_to_a_device(db, server_run, monkeypatch):
    admin, device, thread, run = server_run
    await db.commit()
    real = message_dispatch.send_session_message

    async def late(*args, **kwargs):
        async with db_core.async_session_factory() as other:
            await change_runtime(other, await other.get(WorkflowRun, run.id), user=admin, raw=_on(device))
            await other.commit()
        return await real(*args, **kwargs)

    monkeypatch.setattr(message_dispatch, "send_session_message", late)
    await _start(db, thread, run)
    _assert_only_the_device_drives(run, await _jobs(db, thread), device)


async def test_a_server_claim_never_takes_a_step_a_device_already_drives(db):
    admin, _, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    job.status = "idle"
    run.context = {**run.context, server.CONTEXT_KEY: {
        "node_id": "work", "entry": run.node_state["entry"], "state": server.STATE_PENDING}}
    await db.commit()
    turn = job.turn_id
    await _start(db, thread, run)
    assert (job.status, job.turn_id) == ("idle", turn)
    assert run.status == "running" and server.CONTEXT_KEY not in run.context


@pytest.mark.parametrize("entry", [2, None])
async def test_a_run_started_by_an_earlier_version_moves_to_a_device(db, server_run, entry):
    admin, device, thread, run = server_run
    run.node_state = {**run.node_state, "entry": entry}
    run.context = {**run.context, server.CONTEXT_KEY: {"node_id": "work", "entry": entry, "state": "started"}}
    await change_runtime(db, run, user=admin, raw=_on(device))
    _assert_only_the_device_drives(run, await _jobs(db, thread), device)


async def test_only_the_step_adapters_start_agent_turns():
    package = Path(server.__file__).parent
    starts = set()
    for path in package.rglob("*.py"):
        name = path.relative_to(package).as_posix()
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom):
                names = {alias.name for alias in node.names}
                starts |= {name} if names & {"start_device_turn", "send_session_message"} else set()
            if isinstance(node, ast.Attribute) and node.attr in {"start_device_turn", "send_session_message"}:
                starts.add(name)
    # ``work_git`` sends the launcher's git operations, never an agent turn.
    assert starts == {"runtime_target/adapter.py", "runtime_target/server_adapter.py", "teamwork/work_git.py"}
