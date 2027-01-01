"""The HTTP surface and the REST connector load without the ServiceNow Work adapter; an adapter is never an activation."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.db import get_db
from app.services.auth import get_current_user
from app.services.secure_work.servicenow.intake import put_intake
from tests.fresh_interpreter_support import run_python_probe
from tests.servicenow_intake_support import INCIDENTS_PATH, WritingStub, incident, stub, workspace

BACKEND = Path(__file__).resolve().parents[3]
ADAPTER = "app.services.secure_work.servicenow"

_PROBE = f"""
import asyncio, json, sys
from pathlib import Path

import app.services.knowledge.sources.sync.rest_connection
import app.services.knowledge.sources.sync.rest_source
import app.services.rest_connector.intake_listing
from fastapi import FastAPI, HTTPException
from app.http_setup import configure_http
from app.web.routers import panel_connectors

application = FastAPI()
configure_http(application, static_dir=Path("missing-static"))


print(json.dumps({{
    "paths": sorted(application.openapi()["paths"]),
    "panel": application.url_path_for("panel_list_connectors"),
    "panel_handler": hasattr(panel_connectors, "panel_servicenow_limit_values"),
    "adapter_modules": [name for name in sys.modules if name.startswith("{ADAPTER}")],
}}))
"""


def _link_without(source: Path, target: Path, removed: tuple[str, ...]) -> None:
    target.mkdir()
    for entry in source.iterdir():
        if entry.name != removed[0]:
            (target / entry.name).symlink_to(entry)
        elif len(removed) > 1:
            _link_without(entry, target / entry.name, removed[1:])


@pytest.fixture(scope="module")
def without_adapter(tmp_path_factory) -> dict:
    root = tmp_path_factory.mktemp("no_adapter")
    _link_without(BACKEND / "app", root / "app", ("connector_packs", "servicenow"))
    env = {**os.environ, "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    probe = run_python_probe(_PROBE, cwd=root, env=env)
    assert probe.returncode == 0, probe.stderr[-3000:]
    return json.loads(probe.stdout.strip().splitlines()[-1])


def test_the_http_surface_loads_without_the_adapter(without_adapter):
    paths = without_adapter["paths"]
    assert without_adapter["adapter_modules"] == []
    assert not [path for path in paths if "servicenow-intake" in path or "servicenow-worknote" in path]
    assert "/api/v1/secure-work/workspaces/{project_id}/intake/{intake_id}/sync" in paths
    assert without_adapter["panel"].endswith("/chat/api/panel/connectors")


def test_the_panel_has_no_missing_adapter_endpoint(without_adapter):
    assert not without_adapter["panel_handler"]
    assert not any("servicenow" in path for path in without_adapter["paths"])


def test_the_installed_adapter_keeps_its_routes():
    from app.main import app

    paths = app.openapi()["paths"]
    for path in ("servicenow-intake/{project_id}", "servicenow-intake/{project_id}/sync",
                 "work-items/{work_item_id}/servicenow-worknote"):
        assert f"/api/v1/secure-work/{path}" in paths


def test_a_leftover_directory_is_not_an_installed_adapter(tmp_path, monkeypatch):
    from app.services.secure_work.intake.errors import adapter_installed

    (tmp_path / "leftover_adapter" / "__pycache__").mkdir(parents=True)
    monkeypatch.syspath_prepend(str(tmp_path))
    assert adapter_installed(ADAPTER) is True
    assert adapter_installed("leftover_adapter") is False
    assert adapter_installed("never_installed_adapter") is False


def test_the_old_import_path_names_the_same_error():
    from app.services.secure_work.intake import errors
    from app.services.secure_work.servicenow import source

    assert source.IntakeSourceError is errors.IntakeSourceError
    assert source.source_error is errors.source_error


@pytest.mark.parametrize(("code", "refusal", "status"), [
    ("servicenow_connection_not_configured", False, 409),
    ("servicenow_endpoint_not_configured", False, 409),
    ("servicenow_assignment_groups_not_allowed", False, 409),
    ("intake_connection_unavailable", False, 409),
    ("connection_disabled", False, 409),
    ("custom_rest_role_required", True, 409),
    ("servicenow_endpoint_unreachable", False, 502),
])
def test_a_source_error_keeps_its_status(code, refusal, status):
    from app.services.secure_work.intake.errors import IntakeSourceError, source_error

    error = IntakeSourceError(code, "refused")
    error.refusal = refusal
    answer = source_error(error)
    assert answer.status_code == status
    assert answer.detail == {"state": "failed", "code": code, "message": f"{code}: refused"}


@pytest.fixture
def sn(monkeypatch):
    instance = WritingStub(incidents=0, changes=0)
    instance.data[INCIDENTS_PATH] = [incident(1, "New")]
    yield from stub(monkeypatch, instance)


async def test_a_disabled_intake_is_previewed_but_never_synced(db, sn):
    from app.connector_packs.servicenow.work_api import router

    project_id, admin = await workspace(db)
    row = await put_intake(db, project_id=project_id, user=admin, activate_new=False,
                           payload={"connection_id": "default", "tables": ["incident"]})
    await db.commit()
    app = FastAPI()
    app.include_router(router)

    async def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    route = f"/api/v1/secure-work/servicenow-intake/{project_id}"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://sn.test") as client:
        refused = await client.post(f"{route}/sync")
        assert refused.status_code == 409
        assert refused.json()["detail"]["code"] == "intake_not_enabled"
        assert (await client.post(f"{route}/preview")).status_code == 200
        row.is_active = True
        await db.commit()
        assert (await client.post(f"{route}/sync")).status_code == 200
