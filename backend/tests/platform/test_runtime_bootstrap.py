from __future__ import annotations

import ast
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app import runtime_bootstrap, runtime_lifecycle
from app.models import Scheduler, TaskRun
from app.runtime_lifecycle import (
    PlatformRuntimeNotInstalledError,
    find_task_scheduler,
    get_platform_runtime,
    get_task_scheduler,
    install_platform_runtime,
    replace_platform_runtime_for_tests,
    set_runtime_session_factory,
)
from app.services.admin.provider.admin_scheduler_service import create_scheduler, delete_scheduler, update_scheduler
from app.services.admin.task.task_run_control import cancel_task_run
from app.services.workflow_runs import automation
from tests.action_agent_binding_support import _task
from tests.fresh_interpreter_support import run_python_probe
from tests.guards._support import BACKEND
from tests.scheduler.test_action_runtime_admission import _project

IMPORT_PROBE = """
import sys
import app.runtime_lifecycle
print("LOADED", [name for name in sys.modules if name.startswith(("app.scheduler", "app.runtime_setup", "app.db"))])
"""
MODULE_LAUNCH_PROBE = """
import runpy, sys
import uvicorn
import app.runtime_setup as setup

built = []
build = setup.build_platform_runtime
setup.build_platform_runtime = lambda factory: built.append(1) or build(factory)

def run(target, **_options):
    import app.main
    launched = sys.modules["__main__"].__dict__.get("platform_runtime")
    print("BUILT", len(built), app.main.platform_runtime is launched, app.main.task_scheduler is launched.task_scheduler)

uvicorn.run = run
sys.argv = ["app.main"]
runpy.run_module("app.main", run_name="__main__", alter_sys=True)
"""


class _Scheduler:
    session_factory = None

    def set_session_factory(self, session_factory) -> None:
        self.session_factory = session_factory


def _runtime() -> SimpleNamespace:
    return SimpleNamespace(async_session_factory="old", task_scheduler=_Scheduler())


@pytest.fixture
def no_runtime():
    previous = runtime_lifecycle._platform_runtime
    replace_platform_runtime_for_tests(None)
    yield
    replace_platform_runtime_for_tests(previous)


def test_an_uninstalled_runtime_is_an_explicit_error(no_runtime) -> None:
    for access in (get_platform_runtime, get_task_scheduler, lambda: set_runtime_session_factory("new")):
        with pytest.raises(PlatformRuntimeNotInstalledError):
            access()
    assert find_task_scheduler() is None


def test_a_second_runtime_is_refused(no_runtime) -> None:
    runtime = _runtime()
    install_platform_runtime(runtime)
    install_platform_runtime(runtime)
    with pytest.raises(RuntimeError, match="already installed"):
        install_platform_runtime(_runtime())
    assert get_platform_runtime() is runtime
    assert find_task_scheduler() is get_task_scheduler() is runtime.task_scheduler


def test_bootstrap_builds_once_and_then_only_rebinds_the_session_factory(no_runtime, monkeypatch) -> None:
    built = []
    monkeypatch.setattr(runtime_bootstrap, "build_platform_runtime", lambda factory: built.append(factory) or _runtime())
    first = runtime_bootstrap.bootstrap_platform_runtime("one")
    assert runtime_bootstrap.bootstrap_platform_runtime("two") is first is get_platform_runtime()
    assert built == ["one"]
    assert (first.async_session_factory, first.task_scheduler.session_factory) == ("two", "two")


def test_a_failed_build_installs_nothing(no_runtime, monkeypatch) -> None:
    def broken(_factory):
        raise ValueError("no build")

    monkeypatch.setattr(runtime_bootstrap, "build_platform_runtime", broken)
    with pytest.raises(ValueError, match="no build"):
        runtime_bootstrap.bootstrap_platform_runtime("one")
    assert find_task_scheduler() is None


def test_the_holder_imports_neither_the_scheduler_nor_the_builder() -> None:
    result = run_python_probe(IMPORT_PROBE, cwd=BACKEND)
    assert result.returncode == 0, result.stderr[-3000:]
    assert "LOADED []" in result.stdout


def test_only_the_entry_points_bootstrap_the_runtime() -> None:
    callers = set()
    for path in (BACKEND / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "bootstrap_platform_runtime" in text and any(
                isinstance(node, ast.Name) and node.id == "bootstrap_platform_runtime"
                for node in ast.walk(ast.parse(text))):
            callers.add(path.name)
    assert callers == {"main.py", "worker_main.py"}


def test_module_launch_shares_one_runtime_with_the_served_app() -> None:
    result = run_python_probe(MODULE_LAUNCH_PROBE, cwd=BACKEND)
    assert result.returncode == 0, result.stderr[-3000:]
    assert "BUILT 1 True True" in result.stdout


async def test_a_host_without_a_scheduler_still_cancels_a_run(db, no_runtime) -> None:
    task = await _task(db, await _project(db), binding="task_definition")
    run = TaskRun(id=str(uuid.uuid4()), task_id=task.id, status="running", trigger_type="manual",
                  started_by=task.owner_id, input_={})
    db.add(run)
    await db.commit()
    assert await cancel_task_run(db, task_id=task.id, run_id=run.id) == {"status": "cancelled"}
    await db.refresh(run)
    assert run.status == "cancelled"


async def test_a_host_without_a_scheduler_still_stores_schedules(db, no_runtime) -> None:
    task = await _task(db, await _project(db), binding="task_definition")
    created = await create_scheduler(db, user_id=task.owner_id, payload={
        "name": "nightly", "cron_expression": "0 2 * * *", "task_id": task.id})
    updated = await update_scheduler(db, scheduler_id=created["id"], payload={"is_active": False})
    assert updated["is_active"] is False
    assert await delete_scheduler(db, scheduler_id=created["id"]) == {"status": "deleted"}
    assert await db.scalar(select(func.count(Scheduler.id)).where(Scheduler.id == created["id"])) == 0


async def test_a_redrive_without_a_scheduler_stays_pending(no_runtime, monkeypatch) -> None:
    commits = []

    async def answer(value):
        return value

    run = SimpleNamespace(
        id="run", context={automation.REDRIVE_STATE_KEY: {"state": "pending"}}, status=automation.STATUS_RUNNING,
        workflow_kind=automation.KIND_PHASED, current_node_id="node", requested_by="requester")
    thread = SimpleNamespace(user_id="service", metadata_={})
    db = SimpleNamespace(get=lambda *_args: answer(thread), commit=lambda: answer(commits.append(1)))
    graph = SimpleNamespace(nodes={"node": SimpleNamespace(kind="phase")})
    monkeypatch.setattr(automation, "lock_run", lambda *_args: answer(run))
    monkeypatch.setattr(automation, "_action_of", lambda *_args: answer((SimpleNamespace(id="task"), None)))
    monkeypatch.setattr(automation, "main_session_id", lambda *_args: answer("thread"))
    monkeypatch.setattr("app.services.workflow_runs.graph.graph_for_run", lambda *_args: answer(graph))
    monkeypatch.setattr("app.services.workflow_runs.octryx.continuation_marker._device_target", lambda *_args: None)
    with pytest.raises(PlatformRuntimeNotInstalledError):
        await automation.redrive_action_turn(db, run)
    assert run.context[automation.REDRIVE_STATE_KEY] == {"state": "pending"}
    assert commits == []
