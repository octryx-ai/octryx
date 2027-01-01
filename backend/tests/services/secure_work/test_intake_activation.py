"""An intake reads its source only while its stored configuration is active and belongs to the task that runs it."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, update

import app.services.secure_work.jira.jira_sync_source as jira_sync_source
from app.models import BuiltInToolConfig, Project, Scheduler, Task, WorkItem, WorkItemSyncConfig, WorkItemSyncRun
from app.services.secure_work.custom_rest import intake as rest_intake
from app.services.secure_work.intake.registry import GENERIC_SYNC_TASK_TYPE
from app.services.secure_work.intake.scheduled import run_scheduled_intake
from app.services.secure_work.intake.setup import first_run, preview_intake
from app.services.secure_work.intake.sync_now import sync_now
from app.services.secure_work.servicenow.intake import SERVICENOW_SYNC_TASK_TYPE, put_intake
from tests.custom_rest_work_intake_support import _intake, _world, api, pages, ticket  # noqa: F401 - fixture
from tests.egress_support import public_source_dns  # noqa: F401 - fixture
from tests.jira_intake_support import create_jira_intake, intake_user, run_jira_intake
from tests.secure_work_jira_sync_support import _issue
from tests.servicenow_intake_support import INCIDENTS_PATH, WritingStub, incident, stub, workspace

pytestmark = pytest.mark.usefixtures("public_source_dns")
NOT_ENABLED = "intake_not_enabled"
NOT_FOUND = "intake_not_found"
MISMATCH = "intake_task_mismatch"


@pytest.fixture
def sn(monkeypatch):
    instance = WritingStub(incidents=0, changes=0)
    instance.data[INCIDENTS_PATH] = [incident(1, "New")]
    yield from stub(monkeypatch, instance)


@pytest.fixture
def jira_reads(monkeypatch):
    reads: list[str] = []

    async def fetch(_db, *, config, jql, limit):
        reads.append(config.id)
        return {"configured": True, "issues": [_issue("OCX-1", summary="one")], "source_count": 1,
                "source_complete": True, "metadata": {}}

    monkeypatch.setattr(jira_sync_source, "fetch_jira_issues_for_sync", fetch)
    return reads


async def _servicenow(db):
    project_id, admin = await workspace(db)
    row = await put_intake(db, project_id=project_id, payload={"connection_id": "default"}, user=admin,
                           activate_new=True)
    await db.commit()
    return SimpleNamespace(row=row, user=admin, task_type=SERVICENOW_SYNC_TASK_TYPE)


async def _rest(db):
    world = await _world(db)
    row = await _intake(db, world)
    row.is_active = True
    await db.commit()
    return SimpleNamespace(row=row, user=world.admin, task_type=GENERIC_SYNC_TASK_TYPE)


async def _jira(db):
    project = Project(name="jira-activation", config={})
    db.add(project)
    await db.commit()
    created = await create_jira_intake(db, {"name": "Desk", "project_id": project.id,
                                            "filters": {"project_keys": ["OCX"]}})
    return SimpleNamespace(row=await db.get(WorkItemSyncConfig, created["id"]), user=await intake_user(db),
                           task_type="secure_work_jira_sync")


INTAKES = {"servicenow": _servicenow, "custom_rest": _rest, "jira": _jira}


@pytest.fixture(params=sorted(INTAKES))
async def intake(request, db, sn, api, jira_reads):  # noqa: F811
    pages(api, [ticket("T-1")])
    made = await INTAKES[request.param](db)
    tasks = (await db.execute(select(Task).where(Task.task_type == made.task_type))).scalars()
    made.task = next(task for task in tasks if task.config["sync_config_id"] == made.row.id)
    sn.api_requests.clear()
    made.reads = lambda: len(sn.api_requests) + len(api.requests) + len(jira_reads)
    return made


async def _store(db, model, row_id: str, **values) -> None:
    # Another process's write: the objects this session already loaded stay stale.
    await db.execute(update(model).where(model.id == row_id).values(**values)
                     .execution_options(synchronize_session=False))
    await db.commit()


async def _refused(db, intake, call, code: str) -> None:
    with pytest.raises(HTTPException) as refused:
        await call
    assert refused.value.detail["code"] == code
    assert intake.reads() == 0, "refused before the source is read"
    for model in (WorkItem, WorkItemSyncRun):
        assert (await db.execute(select(model.id).where(model.sync_config_id == intake.row.id))).all() == []


def _run(db, intake, analyze=None):
    return run_scheduled_intake(db, task=intake.task, task_run=SimpleNamespace(output=None), analyze=analyze)


async def test_an_active_intake_runs_as_scheduled(db, intake):
    output = await _run(db, intake)
    assert output["summary"]["imported"] == 1 and intake.reads() > 0


async def test_a_queued_run_of_an_intake_disabled_meanwhile_reads_nothing(db, intake):
    await _store(db, WorkItemSyncConfig, intake.row.id, is_active=False)
    assert intake.row.is_active is True, "the loaded row is stale"
    await _refused(db, intake, _run(db, intake), NOT_ENABLED)


async def test_a_queued_run_of_a_deleted_intake_reads_nothing(db, intake):
    await db.execute(delete(WorkItemSyncConfig).where(WorkItemSyncConfig.id == intake.row.id)
                     .execution_options(synchronize_session=False))
    await db.commit()
    await _refused(db, intake, _run(db, intake), NOT_FOUND)


async def test_a_task_of_another_workspace_never_runs_the_intake(db, intake):
    other = Project(name="other-activation", config={})
    db.add(other)
    await db.commit()
    await _store(db, Task, intake.task.id, project_id=other.id)
    await _refused(db, intake, _run(db, intake), MISMATCH)


async def test_a_task_of_another_source_never_runs_the_intake(db, intake):
    other = SERVICENOW_SYNC_TASK_TYPE if intake.row.source_type == "jira" else "secure_work_jira_sync"
    await _store(db, Task, intake.task.id, task_type=other)
    await _refused(db, intake, _run(db, intake), MISMATCH)


async def test_a_queued_task_whose_binding_was_removed_reads_nothing(db, intake):
    await _store(db, Task, intake.task.id, config={})
    await _refused(db, intake, _run(db, intake), NOT_FOUND)


async def test_a_deleted_task_runs_nothing(db, intake):
    await db.execute(delete(Scheduler).where(Scheduler.task_id == intake.task.id))
    await db.execute(delete(Task).where(Task.id == intake.task.id).execution_options(synchronize_session=False))
    await db.commit()
    await _refused(db, intake, _run(db, intake), MISMATCH)


@pytest.mark.parametrize("manual", [sync_now, first_run])
async def test_a_manual_sync_trusts_the_stored_state_not_the_loaded_row(db, intake, manual):
    await _store(db, WorkItemSyncConfig, intake.row.id, is_active=False)
    await _refused(db, intake, manual(db, user=intake.user, row=intake.row), NOT_ENABLED)


async def test_a_setup_preview_of_a_disabled_intake_still_reads(db, intake):
    await _store(db, WorkItemSyncConfig, intake.row.id, is_active=False)
    result = await preview_intake(db, user=intake.user, row=intake.row)
    assert result["sync_run"]["status"] == "completed" and intake.reads() > 0


async def test_a_run_uses_the_stored_settings_not_the_loaded_ones(db, sn):
    made = await _servicenow(db)
    options = {**made.row.sync_options_json, "max_items": 7}
    await _store(db, WorkItemSyncConfig, made.row.id, sync_options_json=options)
    result = await first_run(db, user=made.user, row=made.row)
    assert result["sync_run"]["limit"] in (7, "7")


async def test_supplied_issues_are_not_stored_by_a_disabled_jira_intake(db, jira_reads):
    made = await _jira(db)
    await _store(db, WorkItemSyncConfig, made.row.id, is_active=False)
    made.reads = lambda: len(jira_reads)
    await _refused(db, made, run_jira_intake(db, made.row.id, {"issues": [_issue("OCX-2", summary="two")]}),
                   NOT_ENABLED)


async def test_an_intake_disabled_during_its_run_starts_no_analysis(db, intake, monkeypatch):
    started = []

    async def after_sync(_db, **scope):
        started.append(scope)
        return {"started": 1, "results": []}

    # The run stores its records, then the intake is switched off before the analyses start.
    from app.services.secure_work.intake import pipeline
    from app.services.secure_work.jira import jira_sync

    async def switched_off(values):
        await _store(db, WorkItemSyncConfig, intake.row.id, is_active=False)
        return values

    if intake.row.source_type == "jira":
        original = jira_sync._sync_source_issues

        async def stored(session, **kwargs):
            return await switched_off(await original(session, **kwargs))

        monkeypatch.setattr(jira_sync, "_sync_source_issues", stored)
    else:
        original = pipeline.run_intake

        async def stored(session, **kwargs):
            return await switched_off(await original(session, **kwargs))

        monkeypatch.setattr(pipeline, "run_intake", stored)
    output = await _run(db, intake, analyze=after_sync)
    assert output["summary"]["imported"] == 1 and started == []
    assert output["auto_analyze"] == {"started": 0, "results": []}


async def test_disabling_one_intake_leaves_the_connection_and_other_workspaces_alone(db, sn):
    off, on = await _servicenow(db), await _servicenow(db)
    await _store(db, WorkItemSyncConfig, off.row.id, is_active=False)
    with pytest.raises(HTTPException):
        await first_run(db, user=off.user, row=off.row)
    assert (await first_run(db, user=on.user, row=on.row))["summary"]["imported"] == 1
    connection = (await db.execute(select(BuiltInToolConfig).where(
        BuiltInToolConfig.project_id == off.row.project_id, BuiltInToolConfig.tool_name == "servicenow"))).scalar_one()
    assert connection.is_active is True


async def test_the_custom_rest_runner_itself_refuses_a_disabled_intake(db, api):  # noqa: F811
    world = await _world(db)
    row = await _intake(db, world)
    with pytest.raises(HTTPException) as refused:
        await rest_intake.run_intake(db, row=row, user=world.admin, dry_run=False)
    assert refused.value.detail["code"] == NOT_ENABLED and api.requests == []


async def test_first_run_checks_activation_before_entering_an_extension(db, intake, monkeypatch):
    from app.services.secure_work.intake import setup

    await _store(db, WorkItemSyncConfig, intake.row.id, is_active=False)
    monkeypatch.setattr(setup, "require_source", lambda *_: pytest.fail("disabled intake reached the adapter"))
    await _refused(db, intake, first_run(db, user=intake.user, row=intake.row), NOT_ENABLED)
