"""Installation, Knowledge and Work are three separate choices."""

import pytest
from sqlalchemy import select

from app.models import User, WorkItemSyncConfig
from app.services.secure_work.intake.overview import intake_overview
from app.services.secure_work.intake.registry import SourceRegistry, entry_of, use_registry
from tests.services.secure_work.test_work_intake_overview import _intake, _workspace


@pytest.mark.parametrize("installed", [(), ("jira",), ("servicenow",), ("jira", "servicenow")])
async def test_an_installed_adapter_is_not_a_work_binding(db, installed):
    project = await _workspace(db, jira=True)
    entries = [entry_of(name) for name in installed]
    with use_registry(SourceRegistry(entries)):
        overview = await intake_overview(db, project)
    assert overview["intakes"] == []
    assert {s["kind"] for s in overview["sources"] if s["work_capable"]} == set(installed)
    assert all(s["work"] is None for s in overview["sources"])
    if "jira" in installed:
        jira = next(s for s in overview["sources"] if s["kind"] == "jira")
        assert jira["knowledge"]["sources"] == 1
        assert jira["work_state"] == "no_intake"


async def test_removing_an_adapter_keeps_its_binding_visible_to_the_owning_workspace(db):
    project = await _workspace(db)
    other = await _workspace(db, jira=False)
    admin = await db.scalar(select(User).where(User.username == "admin"))
    row = await _intake(db, project, admin, source_type="jira", is_active=True)
    with use_registry(SourceRegistry()):
        overview = await intake_overview(db, project)
        assert (await intake_overview(db, other))["intakes"] == []
    [saved] = overview["intakes"]
    assert saved["id"] == row.id and saved["source_available"] is False
    source = next(s for s in overview["sources"] if s["kind"] == "jira")
    assert source["work_state"] == "adapter_unavailable"
    assert not source["work_capable"] and source["work"]["active"] == 0
    assert source["knowledge"]["sources"] == 1
    assert (await db.get(WorkItemSyncConfig, row.id)).is_active
