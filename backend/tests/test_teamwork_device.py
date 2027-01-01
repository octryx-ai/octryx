"""Teamwork items on the run's device."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import DeviceJob, Session, UserDevice, WorkflowRunSession
from app.services.devices.job_events import apply_event
from app.services.devices.jobs import start_turn
from app.services.workflow_runs.records import new_chat_session
from app.services.workflow_runs.teamwork import (
    ITEM_METADATA_KEY,
    device_items,
    device_work_state,
    item_key_of,
    work_git,
)
from app.services.workflow_runs.teamwork.device_items import DeviceExecutor
from tests.teamwork_device_support import (  # noqa: F401
    BRANCH,
    FOLDER,
    ITEMS,
    _hub,
    _item_running,
    _jobs,
    _run,
    admitted,
    scheduler,
)


async def _branched(db, run, keys=("api",)):
    state = run.context[device_work_state.GIT_KEY]
    report = {"seq": state["sent"]["seq"], "node_id": "work", "entry": 2, "results": [
        {"op": "branch", "key": key, "branch": f"{BRANCH}--{key}", "state": "branched",
         "folder": f"{FOLDER}/.octryx-items/{key}", "head": "b" * 40} for key in keys]}
    assert await work_git.work_git_reported(db, run, report) == "recorded"


@pytest.mark.asyncio
async def test_each_item_runs_on_its_own_thread_folder_and_model_after_the_main_thread_branched_it(db, scheduler,  # noqa: F811
                                                                                                  admitted):  # noqa: F811
    from app.services.workflow_runs.octryx.contract import run_contract

    admin, device, thread, run = await _run(db)
    executor = await device_items.executor_for(db, run)
    assert executor.name == "device" and executor.capacity(run) == 4

    first = await executor.start(db, run, ITEMS["api"])
    assert first == {"status": "pending", "reason": "branching"}
    [git_job] = [job for job in await _jobs(db, thread.id) if job.status == "offered"]
    view = (await run_contract(db, run))["work_git"]
    assert view["ops"] == [{"op": "branch", "key": "api", "branch": f"{BRANCH}--api"}] and view["seq"] == 1
    assert git_job.id == run.context[device_work_state.GIT_KEY]["sent"]["job_id"]
    await executor.start(db, run, ITEMS["ui"])
    assert run.context[device_work_state.GIT_KEY]["ops"] == [{"op": "branch", "key": "ui", "branch": f"{BRANCH}--ui"}]

    await _branched(db, run)
    assert ("advance",) in scheduler.calls
    started = await executor.start(db, run, ITEMS["api"])
    assert started["status"] == "running" and started["path"] == f"{FOLDER}/.octryx-items/api"
    assert started["branch"] == f"{BRANCH}--api" and started["base"] == "b" * 40
    item_thread = await db.get(Session, started["session_id"])
    assert item_thread.origin == "sub_agent" and item_thread.parent_session_id == thread.id
    assert item_key_of(item_thread) == "api"
    assert item_thread.metadata_["execution_target"]["folder"] == f"{FOLDER}/.octryx-items/api"
    [job] = await _jobs(db, item_thread.id)
    assert (job.folder, job.turn_model, job.device_id) == (f"{FOLDER}/.octryx-items/api", "claude-haiku-5-5", device.id)
    assert "Search API" in job.turn_prompt and "workflow_run_status" in job.turn_prompt
    binding = (await db.execute(select(WorkflowRunSession).where(
        WorkflowRunSession.session_id == item_thread.id))).scalar_one()
    assert (binding.role, binding.active, binding.run_id) == ("item", True, run.id)


@pytest.mark.asyncio
async def test_an_item_model_the_workspace_refuses_never_starts_on_the_device_default(db, scheduler):  # noqa: F811
    from app.models import WorkflowRunEvent

    admin, device, thread, run = await _run(db)
    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 1, "branched": {
        "api": {"folder": f"{FOLDER}/.octryx-items/api", "branch": f"{BRANCH}--api", "head": "b" * 40}}}}
    started = await DeviceExecutor(slots=4).start(db, run, ITEMS["api"])
    assert (started["status"], started["refused"]) == ("pending", "device_turn_refused: device_model_not_allowed")
    assert await _jobs(db, started["session_id"]) == []
    events = (await db.execute(select(WorkflowRunEvent).where(WorkflowRunEvent.run_id == run.id,
                                                              WorkflowRunEvent.kind == "run_turn_model_refused"))
              ).scalars().all()
    assert "claude-haiku-5-5" in [event.detail["model"] for event in events]


@pytest.mark.asyncio
async def test_a_busy_device_keeps_the_item_pending(db, scheduler):  # noqa: F811
    admin, device, thread, run = await _run(db, slots=2)
    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 1, "branched": {
        "api": {"folder": f"{FOLDER}/.octryx-items/api", "branch": f"{BRANCH}--api", "head": "b" * 40}}}}
    for _ in range(2):
        other = await new_chat_session(db, admin, thread.project_id)
        await start_turn(db, owner_user_id=admin.id, device=await db.get(UserDevice, device.id),
                         session_id=other.id, workspace_id=thread.project_id, folder=FOLDER, profile="governed",
                         prompt="someone else's turn")
    started = await DeviceExecutor(slots=2).start(db, run, ITEMS["api"])
    assert (started["status"], started["reason"]) == ("pending", "device_busy") and started["session_id"]
    assert await DeviceExecutor(slots=2).start(db, run, ITEMS["api"]) == started


@pytest.mark.asyncio
async def test_the_work_git_report_merges_or_conflicts_and_sets_the_runs_change(db, scheduler):  # noqa: F811
    admin, device, thread, run = await _run(db)
    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 4, "branched": {"api": {}, "ui": {}}, "sent": {
        "seq": 4, "job_id": "j", "node_id": "work", "entry": 2,
        "ops": [{"op": "merge", "key": "api"}, {"op": "merge", "key": "ui"}]}}}
    stale = {"seq": 3, "results": [{"op": "merge", "key": "api", "state": "merged"}]}
    assert await work_git.work_git_reported(db, run, stale) == "stale" and scheduler.calls == []

    report = {"seq": 4, "node_id": "work", "entry": 2, "results": [
        {"op": "merge", "key": "api", "state": "merged", "head": "c" * 40},
        {"op": "merge", "key": "ui", "state": "conflict", "files": ["app.py"]}],
        "change": {"base": "a" * 40, "patch": "diff --git a/server/search.py b/server/search.py\n"}}
    assert await work_git.work_git_reported(db, run, report) == "recorded"
    assert ("merge_reported", "api", True, None, "c" * 40) in scheduler.calls
    assert ("merge_reported", "ui", False, ["app.py"], None) in scheduler.calls
    assert scheduler.calls[-1] == ("advance",)
    change = run.context["device_change"]
    assert change["patch"].startswith("diff --git a/server/search.py") and not change["base_unavailable"]
    state = run.context[device_work_state.GIT_KEY]
    assert state["sent"] is None and not {"api", "ui"} & set(state["branched"]) and state["resync"] == ["ui"]


@pytest.mark.asyncio
@pytest.mark.usefixtures("admitted")
async def test_a_failed_item_turn_reaches_the_scheduler_and_work_git_done_is_no_failure(db, scheduler):  # noqa: F811
    admin, device, thread, run = await _run(db)
    started, job = await _item_running(db, run)
    await apply_event(db, job, "job_accepted", {"turn_id": job.turn_id}, limits={})
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "error",
                                                 "result_text": "API Error: 503 no available server"}, limits={})
    finished = [call for call in scheduler.calls if call[0] == "item_finished"]
    assert finished and finished[0][1:4] == ("api", "failed", True)

    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 1, "ops": [{"op": "branch", "key": "ui",
                                                                               "branch": f"{BRANCH}--ui"}]}}
    job_id = await work_git.flush(db, run)
    git_job = await db.get(DeviceJob, job_id)
    await work_git.work_git_reported(db, run, {"seq": 2, "results": [
        {"op": "branch", "key": "ui", "state": "branched", "folder": f"{FOLDER}/.octryx-items/ui"}]})
    await apply_event(db, git_job, "job_rejected", {"turn_id": git_job.turn_id, "reason": "work_git_done"},
                      limits={})
    assert git_job.status == "idle" and git_job.turn_state == "done" and git_job.status_reason is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("setup", "reason"), [
    ({"slots": 1}, device_work_state.FALLBACK_ONE_SLOT),
    ({"parallel": False}, device_work_state.FALLBACK_NOT_PARALLEL),
])
async def test_the_sequential_fallback_matrix(db, scheduler, admitted, setup, reason):  # noqa: F811
    admin, device, thread, run = await _run(db, **setup)
    executor = await device_items.executor_for(db, run)
    assert (executor.name, executor.sequential, executor.capacity(run)) == ("sequential", reason, 1)
    started = await executor.start(db, run, ITEMS["api"])
    assert started["status"] == "running" and started["session_id"] == thread.id and started["path"] == FOLDER
    job = await db.get(DeviceJob, started["job_id"])
    assert (job.folder, job.turn_model, job.session_id) == (FOLDER, "claude-haiku-5-5", thread.id)
    assert device_work_state.GIT_KEY not in run.context or not run.context[device_work_state.GIT_KEY].get("ops")
    await executor.merge(db, run, {**ITEMS["api"], "status": "done"})
    assert ("merge_reported", "api", True, None, None) in scheduler.calls


@pytest.mark.asyncio
async def test_a_server_runner_with_one_slot_branches_each_item(db, scheduler, admitted):  # noqa: F811
    _admin, device, _thread, run = await _run(db, slots=1)
    device.service_kind = "runner"
    executor = await device_items.executor_for(db, run)
    assert (executor.name, executor.capacity(run)) == ("device", 1)
    started = await executor.start(db, run, ITEMS["api"])
    assert started == {"status": "pending", "reason": "branching"}
    assert [op["op"] for op in run.context[device_work_state.GIT_KEY]["sent"]["ops"]] == ["branch"]


@pytest.mark.asyncio
async def test_a_run_whose_thread_is_on_no_device_fails_its_items_visibly(db, scheduler):  # noqa: F811
    _admin, _device, thread, run = await _run(db)
    thread.metadata_ = {key: value for key, value in thread.metadata_.items() if key != "execution_target"}
    executor = await device_items.executor_for(db, run)
    assert (executor.sequential, executor.capacity(run)) == (device_work_state.FALLBACK_NO_DEVICE, 1)
    started = await executor.start(db, run, ITEMS["api"])
    assert started["status"] == "failed" and "no longer runs on a device" in started["reason"]


@pytest.mark.asyncio
@pytest.mark.usefixtures("admitted")
async def test_a_failed_branch_falls_back_to_sequential(db, scheduler):  # noqa: F811
    admin, device, thread, run = await _run(db)
    executor = await device_items.executor_for(db, run)
    await executor.start(db, run, ITEMS["api"])
    state = run.context[device_work_state.GIT_KEY]
    await work_git.work_git_reported(db, run, {"seq": state["sent"]["seq"], "results": [
        {"op": "branch", "key": "api", "state": "failed", "detail": "fatal: not a git repository"}]})
    assert run.context[device_work_state.GIT_KEY]["fallback"] == device_work_state.FALLBACK_BRANCH_FAILED
    assert executor.capacity(run) == 1
    for job in await _jobs(db, thread.id):
        job.status = "idle"
    started = await executor.start(db, run, ITEMS["api"])
    assert started["session_id"] == thread.id and started["path"] == FOLDER


@pytest.mark.asyncio
async def test_a_new_device_folder_is_set_up_from_the_platforms_remote(tmp_path):
    import subprocess

    from app.services.workflow_runs.workspace.preparation import _server_remote

    copy_ = tmp_path / "copy"
    copy_.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=copy_, check=True)
    subprocess.run(["git", "remote", "add", "origin", "https://x-token-auth:secret@bitbucket.org/octryx/kitchen-helper.git"],
                   cwd=copy_, check=True)
    assert await _server_remote({"local_path": str(copy_)}) == "https://bitbucket.org/octryx/kitchen-helper.git"
    assert await _server_remote({}) == ""


def test_the_item_metadata_key():
    assert ITEM_METADATA_KEY == "workflow_run_item"


@pytest.mark.asyncio
async def test_a_merged_change_keeps_its_own_code_map_facts_for_the_review(db, scheduler):  # noqa: F811
    from app.services.workflow_runs.review.map_facts import render_map_facts

    admin, device, thread, run = await _run(db)
    sent = {"seq": 4, "job_id": "j", "node_id": "work", "entry": 2, "ops": [{"op": "merge", "key": "api"}]}
    delta = {"schema_version": 1, "cut": [], "inputs_cut": False, "facts": [
        {"kind": "route_guard_removed", "route": "GET /search", "handler": "server/search.py#search",
         "guard": {"via": "parameter", "kind": "depends", "symbol": "server/auth.py#require_user"}}]}
    change = {"base": "a" * 40, "patch": "diff --git a/server/search.py b/server/search.py\n"}
    merged = {"op": "merge", "key": "api", "state": "merged", "head": "c" * 40}
    run.context = {**run.context, "code_map_delta": {"schema_version": 1, "facts": [], "cut": [], "inputs_cut": False},
                   device_work_state.GIT_KEY: {"seq": 4, "branched": {"api": {}}, "sent": sent}}
    report = {"seq": 4, "node_id": "work", "entry": 2, "results": [merged], "change": change, "code_map_delta": delta}
    assert await work_git.work_git_reported(db, run, report) == "recorded"
    calls = list(scheduler.calls)
    assert await work_git.work_git_reported(db, run, report) == "stale"
    assert scheduler.calls == calls
    assert run.context["code_map_delta"] == delta
    assert "server/auth.py#require_user (parameter level) removed" in render_map_facts(run.context["code_map_delta"],
                                                                                        "0011223344556677")

    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 5, "branched": {"api": {}}, "sent": {**sent, "seq": 5}}}
    malformed = {**report, "seq": 5, "code_map_delta": {"facts": "everything"}}
    assert await work_git.work_git_reported(db, run, malformed) == "recorded"
    assert "code_map_delta" not in run.context


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["entry", "node", "next_pass", "partial", "duplicate", "other", "op", "bool_seq",
                                     "bad_state", "extra", "stopped", "files", "kept_files",
                                     "conflicts", "unmerged_change", "wrong_branch"])
async def test_git_report_must_cover_the_pending_pass_exactly_once(db, scheduler, invalid):  # noqa: F811
    from copy import deepcopy

    _, _, _, run = await _run(db)
    ops = [{"op": "merge", "key": key} for key in ("api", "ui")]
    sent = {"node_id": "work", "entry": 2, "seq": 1, "ops": ops}
    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 1, "sent": sent}}
    results = [{**op, "state": "merged"} for op in ops]
    report = {"node_id": "work", "entry": 2, "seq": 1, "results": results}
    if invalid == "next_pass":
        run.node_state = {"entry": 3}
    elif invalid == "stopped":
        run.status = "stopped"
    elif invalid == "partial":
        results.pop()
    elif invalid == "extra":
        results.append(None)
    elif invalid == "duplicate":
        results[1] = results[0]
    elif invalid == "other":
        results[1]["key"] = "other"
    elif invalid == "op":
        results[1].update(op="branch", state="branched")
    elif invalid in ("files", "kept_files", "conflicts"):
        results[1][invalid] = 42
    elif invalid == "unmerged_change":
        for result in results:
            result["state"] = "failed"
        report["change"] = {"patch": "unexpected"}
    elif invalid == "wrong_branch":
        ops[1]["branch"] = "feature"
        results[1]["branch"] = "Feature"
    elif invalid == "bad_state":
        results[1]["state"] = "branched"
    else:
        report.update({"entry": {"entry": 1}, "node": {"node_id": "other"}, "bool_seq": {"seq": True}}[invalid])
    before = deepcopy(run.context)
    assert await work_git.work_git_reported(db, run, report) == "stale"
    assert run.context == before
    assert scheduler.calls == []
