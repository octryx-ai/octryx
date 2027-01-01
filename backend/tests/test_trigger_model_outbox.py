"""The trigger outbox belongs to the model layer: mapping the models alone is enough to emit Work item events."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import Column, Integer, event, func, select
from sqlalchemy.orm import Mapper, configure_mappers, registry

from app.models import Project, TriggerEvent, WorkItem
from tests.flow_support import tickets  # noqa: F401 - fixture

BACKEND = Path(__file__).resolve().parents[1]

# A fresh process that imports only a model module and writes through a plain Session.
MODEL_ONLY = """
import sys
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, configure_mappers
from app.models.runtime.trigger import TriggerEvent
from app.models import Project, WorkItem
from app.models.runtime.trigger_outbox import registered_row_events

assert registered_row_events(WorkItem) == [], "registered before the mappers were configured"
configure_mappers()
assert len(registered_row_events(WorkItem)) == 1
engine = create_engine("sqlite://")
for model in (Project, WorkItem, TriggerEvent):
    model.__table__.create(engine)
with Session(engine) as session:
    session.add(WorkItem(id="item-1", project_id="workspace-1", source_type="platform", source_key="OX-1",
                         title="Only models"))
    session.flush()
    written = session.connection().execute(select(TriggerEvent.type, TriggerEvent.subject_id)).all()
    assert [tuple(row) for row in written] == [("work_item.created", "item-1")], written
    session.rollback()
    assert session.connection().execute(select(func.count()).select_from(TriggerEvent)).scalar() == 0
loaded = sorted(name for name in sys.modules if name.startswith("app.services.flows"))
assert loaded == [], loaded
"""


def test_a_process_that_only_maps_the_models_emits_in_the_same_flush_without_loading_flows():
    done = subprocess.run([sys.executable, "-c", MODEL_ONLY], cwd=BACKEND, capture_output=True, text=True,
                          timeout=120, check=False)
    assert done.returncode == 0, done.stderr


def test_the_work_item_collector_is_registered_exactly_once_however_often_mappers_are_configured():
    from app.services.flows.trigger_outbox import registered_row_events
    from app.services.flows.trigger_work_items import collect, register_work_item_events

    configure_mappers()
    fired = []
    event.listen(Mapper, "after_configured", lambda: fired.append(True), once=True)
    late = registry()
    late.mapped(type("Late", (), {"__tablename__": "late", "id": Column(Integer, primary_key=True)}))
    configure_mappers()  # a mapper added later configures again and fires the hook again
    late.dispose()
    assert fired == [True]
    register_work_item_events()
    assert registered_row_events(WorkItem).count(collect) == 1


def test_the_flow_modules_share_the_model_layers_outbox():
    from app.models.runtime import trigger_outbox as lower
    from app.models.runtime import trigger_work_items as lower_items
    from app.services.flows import trigger_outbox, trigger_work_items

    for name in set(trigger_outbox.__all__) - {"tool_call_cause"}:
        assert getattr(trigger_outbox, name) is getattr(lower, name)
    for name in trigger_work_items.__all__:
        assert getattr(trigger_work_items, name) is getattr(lower_items, name)


@pytest.mark.asyncio
async def test_the_catalog_offers_the_work_item_types_but_not_the_lane_change(db):
    from app.services.flows.trigger_catalog import bindable_types

    offered = {item.type: item for item in await bindable_types(db, "no-workspace") if item.subject_kind == "work_item"}
    for type_ in ("work_item.created", "work_item.status_changed", "work_item.assigned", "work_item.updated"):
        assert offered[type_].external
    assert "work_item.lane_changed" not in offered


@pytest.mark.parametrize("config", [
    None, {}, {"flows": None}, {"flows": {"sources": None}}, {"flows": {"sources": ["jsm"]}},
    {"flows": {"sources": {"jsm": None}}}, {"flows": {"sources": {"jsm": "HELP"}}}, {"flows": {"sources": {"jsm": {}}}},
    {"flows": {"sources": {"jsm": {"project_key": ""}}}}, {"flows": {"sources": {"jira": {"project_key": "OPS"}}}},
    {"flows": {"sources": {"jsm": {"project_key": "help"}}}},
])
def test_the_desk_label_reads_the_binding_the_workspace_admin_stored(config):
    from app.models.runtime.trigger_work_items import desk_projects
    from app.services.workflow_runs.sources.binding import bindings

    project = SimpleNamespace(config=config)
    key = (bindings(project).get("jsm") or {}).get("project_key")
    assert desk_projects(project) == ({str(key).upper()} if key else set())
    assert desk_projects(None) == set()


def test_the_desk_label_follows_what_binding_a_source_writes():
    from app.models.runtime.trigger_work_items import desk_projects
    from app.services.workflow_runs.sources import binding

    project = SimpleNamespace(config={binding.FLOWS_KEY: {binding.BINDINGS_KEY: {"jsm": {"project_key": "desk"}}}})
    assert desk_projects(project) == {"DESK"}


@pytest.mark.asyncio
async def test_a_failed_outbox_write_fails_the_change_and_a_commit_wakes_once(db, tickets):  # noqa: F811
    from app.models.runtime import trigger_outbox

    workspace_id = (await db.execute(select(Project.id).where(Project.name == "acme-orders"))).scalar_one()
    woken = []

    def waker():
        woken.append(True)

    def refuse(_connection, _cursor, statement, *_rest):
        if "INSERT INTO trigger_events" in statement:
            raise RuntimeError("outbox down")

    trigger_outbox.on_commit(waker)
    trigger_outbox.on_commit(waker)
    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", refuse)
    try:
        db.add(WorkItem(project_id=workspace_id, source_type="platform", source_key="OX-1", title="Lost together"))
        with pytest.raises(RuntimeError, match="outbox down"):
            await db.commit()
        await db.rollback()
    finally:
        event.remove(engine, "before_cursor_execute", refuse)
    try:
        lost = select(func.count()).select_from(WorkItem).where(WorkItem.title == "Lost together")
        assert await db.scalar(lost) == 0 and woken == []
        db.add(WorkItem(project_id=workspace_id, source_type="platform", source_key="OX-2", title="Kept together"))
        await db.flush()
        assert await db.scalar(select(func.count()).select_from(TriggerEvent)) == 1 and woken == []
        await db.commit()
        assert woken == [True]
    finally:
        trigger_outbox._WAKERS.remove(waker)
