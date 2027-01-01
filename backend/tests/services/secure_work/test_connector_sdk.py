"""Exercise an external package through the real host, replacing only package discovery and HTTP."""
from types import SimpleNamespace

import octryx_connectors as sdk
import pytest
from fastapi import HTTPException

from app.services.secure_work.intake import registry, setup
from tests.custom_rest_work_intake_support import _items, _world, api, pages, ticket  # noqa: F401
from tests.egress_support import public_source_dns  # noqa: F401

pytestmark = pytest.mark.usefixtures("public_source_dns")


def provider(monkeypatch, key, *, operation="list_tickets", version="1.0.0"):
    def convert(r):
        return sdk.Item(r["number"], r["summary"], r["state"]["name"], closed=r["state"]["name"] == "Done")

    spec = sdk.Connector(key, "Tracker", version, sdk.WorkFeed(operation, convert, role="agent"))
    monkeypatch.setattr(sdk, "entry_points", lambda **kw: [SimpleNamespace(name=key, load=lambda: spec)])
    return registry.use_registry(registry.host_registry())


async def save(db, world):
    row = await setup.save_intake(db, user=world.admin, project_id=world.project_id,
                                  draft={"source_type": world.key, "connection_id": world.key,
                                         "name": "Requests", "schedule": {"preset": "manual"}})
    await db.commit()
    return row


async def test_package_lifecycle(db, api, monkeypatch):  # noqa: F811
    world = await _world(db)
    with provider(monkeypatch, world.key):
        assert world.key in registry.source_types()
        pages(api, [ticket("A"), ticket("X", group="G2")], [ticket("B")])
        row = await save(db, world)
        assert not row.is_active
        args = dict(user=world.admin, row=row)
        with pytest.raises(HTTPException):
            await setup.set_intake_active(db, **args, active=True)
        await setup.preview_intake(db, **args)
        await db.commit()
        assert not await _items(db, world)
        await setup.set_intake_active(db, **args, active=True)
        await db.commit()
        await setup.first_run(db, **args)
        await db.commit()
        items = await _items(db, world)
        assert set(items) == {"A", "B"}
        pages(api, [ticket("A", "Done")])
        await setup.first_run(db, **args)
        await db.commit()
        updated = await _items(db, world)
        assert updated["A"].id == items["A"].id
        assert updated["A"].source_status == "Done"
        assert updated["B"].source_status == "New"
    with provider(monkeypatch, world.key, version="2.0.0"):
        with pytest.raises(HTTPException) as exc:
            await setup.first_run(db, **args)
        assert exc.value.status_code == 409
    monkeypatch.setattr(sdk, "entry_points", lambda **kw: [])
    with registry.use_registry(registry.host_registry()):
        assert registry.source_for(world.key) is None


async def test_write_operation_refused(db, monkeypatch):
    world = await _world(db)
    with provider(monkeypatch, world.key, operation="set_status"):
        with pytest.raises(HTTPException):
            await save(db, world)


async def test_admin_can_import_disabled_template(db):
    from app.services.rest_connector.definitions import create_definition

    spec = sdk.Connector("requests_feed", "Requests", "1.0.0", sdk.WorkFeed("list_items", sdk.Item, path="/items"))
    result = await create_definition(db, spec.definition(), actor_user_id=None)
    assert not result["is_active"]
    assert not result["operations"][0]["enabled"]
    assert not result["operations"][0]["grants"]


async def test_generated_package_from_disk_through_scheduled_sync(db, api, monkeypatch, tmp_path):  # noqa: F811
    from importlib.metadata import EntryPoint

    from octryx_connectors.cli import scaffold
    from sqlalchemy import select

    from app.models import Project, User
    from app.services.rest_connector.connections import create_connection
    from app.services.rest_connector.definitions import create_definition, update_definition, update_operation
    from app.services.secure_work.intake.overview import intake_overview
    from app.services.secure_work.intake.task_schedule import sync_task
    from tests.support.rest_connector_support import API, SECRET

    key = "requests_feed"
    directory = scaffold(key, tmp_path)
    monkeypatch.syspath_prepend(str(directory))
    point = EntryPoint(name=key, value="octryx_connector_requests_feed:CONNECTOR", group=sdk.GROUP)
    monkeypatch.setattr(sdk, "entry_points", lambda **kw: [point])
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(name="Team", config={})
    db.add(project)
    await db.flush()
    world = SimpleNamespace(admin=admin, project_id=project.id, key=key)
    with registry.use_registry(registry.host_registry()):
        source = registry.source_for(key)
        definition = await create_definition(db, source.spec.definition(), actor_user_id=admin.id)
        assert not await source.workspace_connections(db, project.id)
        await create_connection(db, definition["id"], {"base_url": API, "token": SECRET})
        await update_definition(db, definition["id"], {"is_active": True})
        await update_operation(db, definition["id"], definition["operations"][0]["id"], {
            "enabled": True, "grants": [{"role": "agent"}], "records_path": "items"})
        overview = await intake_overview(db, project.id)
        assert any(s["kind"] == key and s["connections"] for s in overview["sources"])
        row = await save(db, world)
        pages(api, [{"id": 123, "title": "Request", "status": "open"}])
        await setup.preview_intake(db, user=admin, row=row)
        await db.commit()
        await setup.set_intake_active(db, user=admin, row=row, active=True)
        await db.commit()
        task = await sync_task(db, row)
        await source.run_scheduled(db, task=task, task_run=None)
        await db.commit()
        assert set(await _items(db, world)) == {"123"}
        await setup.set_intake_active(db, user=admin, row=row, active=False)
        with pytest.raises(ValueError):
            await source.run_scheduled(db, task=task, task_run=None)
