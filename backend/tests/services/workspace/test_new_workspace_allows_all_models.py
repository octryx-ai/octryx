"""A new Workspace may use every model cleared for its level."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import AuditLog, Project, WorkspacePolicy
from app.services.model_access.policy import model_alias_access_decision
from app.services.project.private_workspace import ensure_private_workspace
from app.services.project_lifecycle_service import allow_all_cleared_models
from app.services.workspace_models.store import read_models
from tests.devices.device_support import user_named

pytestmark = pytest.mark.asyncio


async def _refuse(*_args, **_kwargs):
    raise RuntimeError("no catalog")


async def test_a_new_workspace_starts_with_all_cleared_models(client, auth_headers, db):
    response = await client.post("/api/v1/projects", headers=auth_headers,
                                 json={"name": "packmate-defaults-test", "description": "defaults"})
    assert response.status_code in (200, 201), response.text
    models = await read_models(db, response.json()["id"])
    assert models["contract"]["mode"] == "all_cleared", models["contract"]


async def test_a_private_workspace_starts_with_all_cleared_models(db):
    workspace = await ensure_private_workspace(db, await user_named(db, "private-defaults"))
    models = await read_models(db, workspace.id)
    assert models["contract"]["mode"] == "all_cleared", models["contract"]


async def test_the_first_grant_of_a_private_workspace_is_audited(db):
    user = await user_named(db, "private-audited")
    workspace = await ensure_private_workspace(db, user)
    [audit] = (await db.execute(select(AuditLog).where(
        AuditLog.resource_id == workspace.id, AuditLog.action == "admin.workspace.models_updated"))).scalars()
    assert (audit.user_id, audit.details["after"]) == (user.id, {"mode": "all_cleared"})


async def test_a_private_workspace_has_its_grant_without_the_models_store(db, monkeypatch):
    monkeypatch.setattr("app.services.workspace_models.store.read_models", _refuse)
    monkeypatch.setattr("app.services.workspace_models.store.save_models", _refuse)
    user = await user_named(db, "private-no-store")
    workspace = await ensure_private_workspace(db, user)
    assert (workspace.access_mode, workspace.owner_user_id) == ("private", user.id)
    assert model_alias_access_decision("demo-gateway-model", workspace.config).allowed is True


async def test_the_grant_of_a_private_workspace_is_what_the_models_page_would_save(db):
    user = await user_named(db, "private-same-grant")
    workspace_id = (await ensure_private_workspace(db, user)).id
    runtime_policy = select(WorkspacePolicy.runtime_policy).where(WorkspacePolicy.workspace_id == workspace_id)
    model_policy = select(Project.config["model_policy"]).where(Project.id == workspace_id)
    stored = [(await db.execute(query)).scalar_one() for query in (runtime_policy, model_policy)]
    shown = await read_models(db, workspace_id)

    await allow_all_cleared_models(db, workspace_id, actor_id=user.id)
    assert await read_models(db, workspace_id) == shown
    assert [(await db.execute(query)).scalar_one() for query in (runtime_policy, model_policy)] == stored


async def test_a_failed_models_save_never_blocks_a_new_workspace(client, auth_headers, db, monkeypatch, caplog):
    monkeypatch.setattr("app.services.workspace_models.store.save_models", _refuse)
    response = await client.post("/api/v1/projects", headers=auth_headers, json={"name": "failed-save-test"})
    assert response.status_code in (200, 201), response.text
    assert "allow_all_models_failed" in caplog.text
    config = (await db.execute(select(Project.config).where(Project.id == response.json()["id"]))).scalar_one()
    assert model_alias_access_decision("demo-gateway-model", config).allowed is True


async def test_submitted_settings_win_over_the_defaults_of_a_new_workspace(client, auth_headers, db):
    response = await client.post("/api/v1/projects", headers=auth_headers, json={
        "name": "submitted-settings-test",
        "config": {"data_policy": {"classification": "confidential"}, "trace_capture": {"mode": "off"},
                   "model_policy": {"allowed_aliases": [], "denied_aliases": ["not-in-the-catalog"]}}})
    assert response.status_code in (200, 201), response.text
    config = (await db.execute(select(Project.config).where(Project.id == response.json()["id"]))).scalar_one()
    assert config["data_policy"]["classification"] == "confidential"
    assert config["trace_capture"]["mode"] == "off"
    assert config["model_policy"]["denied_aliases"] == ["not-in-the-catalog"]
    assert config["model_policy"]["allow_all_admitted_aliases"] is False
