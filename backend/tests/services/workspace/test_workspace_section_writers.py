"""Each owner writes its Workspace config section through the store, with the check the admin path uses."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import AuditLog, Project
from app.services.admin.project.admin_project_config_service import apply_project_config_patch
from app.services.agent_gateway.sandbox_policy import set_workspace_sandbox_domains
from app.services.agent_gateway.workspace_section import normalize_gateway_section
from app.services.command_safety.reading import platform_settings
from app.services.command_safety.writing import save_workspace_settings
from app.services.data_classification.workspace_section import normalize_data_policy_section
from app.services.runtime_policy_bundle.workspace_section import normalize_runtime_policy_section
from app.services.session_contracts.child_limits import POLICY_KEY
from app.services.standing_approvals.tool_rules import normalize_standing_section
from app.services.tool_approval_policy import normalize_approval_section
from app.services.tool_config.connection_fields import connection_identity_keys
from app.services.work_item_analysis.settings import normalize_analysis_section
from app.services.workspace_config.store import write_config_section
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

ADMIN = "app.services.admin"
OWNERS = tuple(f"app.services.{name}" for name in (
    "agent_gateway", "command_safety", "data_classification", "devices", "knowledge", "standing_approvals",
    "tool_approval", "work_item_analysis", "workflow_runs", "workspace_settings"))

RULE = {"tool_name": "bash", "argument_class": None, "granted_by": "u", "granted_at": "now"}


async def _project(db, config) -> Project:
    project = Project(id=str(uuid.uuid4()), name=f"section-writer-{uuid.uuid4()}", config=config)
    db.add(project)
    await db.commit()
    return project


async def _config_audit(db, project) -> dict:
    await db.flush()
    row = (await db.execute(select(AuditLog).where(
        AuditLog.resource_id == project.id, AuditLog.action == "admin.project_config.updated"))).scalar_one()
    return {key: value for key, value in row.details.items() if key not in {"project_id", "project_name"}}


@pytest.mark.asyncio
@pytest.mark.parametrize(("key", "stored", "value", "normalize"), [
    ("agent_gateway_policy", {"client_permissions": {"deny": ["Bash(rm:*)"], "ask": []}},
     {"session_budget": {"per_user_daily_usd": 5}}, normalize_gateway_section),
    ("data_policy", {"classification": "internal", "kept": 1}, {"classification": ""}, normalize_data_policy_section),
    ("data_policy", {"classification_cleared": True}, {"classification": " Internal "}, normalize_data_policy_section),
    ("runtime_policy", {"active_environment": "dev"}, {"default_bundle": {}}, normalize_runtime_policy_section),
    ("standing_tool_approvals", {}, {"rules": [RULE, RULE]}, normalize_standing_section),
    ("approval_policy", {"mode": "inherit"}, {"mode": "add", "require_for_risks": ["WRITE"],
                                              "unattended_allowed_tools": ["bash"]}, normalize_approval_section),
    ("work_item_analysis", {"cost_cap_usd": 2}, {"ask_reporter": True}, normalize_analysis_section),
])
async def test_an_owner_section_write_equals_the_admin_write(db, auth_user, key, stored, value, normalize):
    by_admin, by_owner = await _project(db, {key: stored, "tts": {}}), await _project(db, {key: stored, "tts": {}})
    await apply_project_config_patch(db, project=by_admin, patch={key: value}, actor_user_id=auth_user.id)
    await write_config_section(
        db, project=by_owner, key=key, value=value, actor_user_id=auth_user.id, normalize=normalize)
    assert by_owner.config == by_admin.config != {key: stored, "tts": {}}
    assert await _config_audit(db, by_owner) == await _config_audit(db, by_admin)


@pytest.mark.asyncio
@pytest.mark.parametrize(("key", "value", "normalize", "detail"), [
    ("agent_gateway_policy", {"nope": 1}, normalize_gateway_section, None),
    ("data_policy", {"classification": "no-such-level"}, normalize_data_policy_section, None),
    ("data_policy", {"overrides": {"nope": True}}, normalize_data_policy_section,
     "data_policy.overrides.nope: classification_override_unknown"),
    ("runtime_policy", {"tool_policy": {}}, normalize_runtime_policy_section,
     "runtime_policy.tool_policy: set the project's tool_policy instead."),
    ("standing_tool_approvals", {"rules": 1}, normalize_standing_section,
     {"errors": [{"code": "invalid_payload", "message": "rules must be a list."}]}),
    ("approval_policy", {"mode": "nope"}, normalize_approval_section,
     {"errors": [{"code": "tool_approval_mode_invalid", "path": "approval_policy.mode"}]}),
    ("work_item_analysis", {"nope": 1}, normalize_analysis_section,
     {"errors": [{"code": "unknown_key", "field": "work_item_analysis.nope"}]}),
])
async def test_an_owner_and_the_admin_path_refuse_alike(db, auth_user, key, value, normalize, detail):
    project = await _project(db, {})
    answers = []
    for write in (
        lambda: apply_project_config_patch(db, project=project, patch={key: value}, actor_user_id=auth_user.id),
        lambda: write_config_section(
            db, project=project, key=key, value=value, actor_user_id=auth_user.id, normalize=normalize),
    ):
        with pytest.raises(HTTPException) as refused:
            await write()
        answers.append((refused.value.status_code, refused.value.detail))
    assert answers[0] == answers[1]
    assert answers[0][0] == 400
    assert detail is None or answers[0][1] == detail
    assert project.config == {}


@pytest.mark.asyncio
async def test_a_replacing_write_drops_the_keys_it_leaves_out(db, auth_user):
    project = await _project(db, {"one": {"a": 1}, "two": 2})
    await write_config_section(db, project=project, key="one", value={"b": 2}, actor_user_id=auth_user.id,
                               normalize=dict, replace=True)
    assert project.config == {"one": {"b": 2}, "two": 2}


@pytest.mark.asyncio
async def test_command_safety_still_refuses_a_stored_runtime_tool_policy(db, auth_user):
    stored = {"runtime_policy": {"tool_policy": {"denylist": ["bash"]}}}
    project = await _project(db, stored)
    assert (await platform_settings(db))["checks"]
    with pytest.raises(HTTPException) as refused:
        await save_workspace_settings(db, project, {"mode": "inherit"}, actor_id=auth_user.id)
    assert refused.value.status_code == 400
    assert project.config == stored


@pytest.mark.asyncio
async def test_the_sandbox_write_commits_and_an_unknown_workspace_is_a_404(db, auth_user):
    project = await _project(db, {})
    await set_workspace_sandbox_domains(db, project_id=project.id, domains=["Example.org"], actor_user_id=auth_user.id)
    await db.rollback()
    await db.refresh(project)
    assert project.config["agent_gateway_policy"]["sandbox"] == {"allowed_domains": ["example.org"]}
    with pytest.raises(HTTPException) as missing:
        await set_workspace_sandbox_domains(db, project_id="missing", domains=[], actor_user_id=auth_user.id)
    assert missing.value.status_code == 404


def test_the_children_section_key_is_no_connection_key():
    assert POLICY_KEY not in connection_identity_keys()


def test_no_owner_imports_the_admin_package():
    # Only the owners are parsed; the other modules stay empty to keep their names resolvable. New cycles are the
    # module boundary guard's check.
    folders = tuple(owner.replace(".", "/") + "/" for owner in OWNERS)
    graph, _private = python_edges(index_sources({
        path: text if path.startswith(folders) else "" for path, text in app_sources().items()}))
    assert all(graph[owner] for owner in OWNERS)
    assert [owner for owner in OWNERS if ADMIN in graph[owner]] == []
