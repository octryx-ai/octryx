"""The admin config write keeps its merge, refusal and audit behaviour on top of the lower Workspace config store."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import AuditLog, Project
from app.services.admin.project.admin_project_config_service import (
    apply_project_config_patch,
    checked_model_policy,
    get_project_config_payload,
    merge_project_config,
    refuse_connection_keys,
)


async def _project(db, config) -> Project:
    project = Project(id=str(uuid.uuid4()), name=f"config-behaviour-{uuid.uuid4()}", config=config)
    db.add(project)
    await db.commit()
    return project


@pytest.mark.asyncio
@pytest.mark.parametrize(("patch", "status", "detail"), [
    ({"agent_gateway_policy": {"nope": 1}}, 400, "agent_gateway_policy.nope: unknown_field"),
    ({"triage_routing": {"routes": []}}, 400,
     {"errors": [{"code": "object_required", "field": "triage_routing.routes"}]}),
    ({"spec_approval": "always"}, 400,
     {"errors": [{"code": "spec_approval_invalid", "message": "spec_approval: one of product_owner, review_passed"}]}),
    ({"model_task_overrides": {"nope": "x"}}, 400, {"errors": [{"code": "model_task_overrides_invalid"}]}),
    ({"runtime_policy": {"tool_policy": {}}}, 400,
     "runtime_policy.tool_policy: set the project's tool_policy instead."),
    ({"model_policy": {"nope": 1}}, 422,
     {"errors": [{"code": "model_policy_invalid", "field": "model_policy.nope"}]}),
    ({"spec_approval": "always", "model_policy": {"nope": 1}}, 400,
     {"errors": [{"code": "spec_approval_invalid", "message": "spec_approval: one of product_owner, review_passed"}]}),
    ({"model_policy": {"nope": 1}, "spec_approval": "always"}, 422,
     {"errors": [{"code": "model_policy_invalid", "field": "model_policy.nope"}]}),
])
async def test_a_refused_patch_keeps_its_answer_and_changes_nothing(db, auth_user, patch, status, detail):
    project = await _project(db, {"tts": {"enabled": True}})
    with pytest.raises(HTTPException) as refused:
        await apply_project_config_patch(db, project=project, patch=patch, actor_user_id=auth_user.id)
    assert (refused.value.status_code, refused.value.detail) == (status, detail)
    assert project.config == {"tts": {"enabled": True}}


@pytest.mark.asyncio
async def test_connection_keys_are_refused_before_any_section_is_read(db, auth_user):
    project = await _project(db, {})
    with pytest.raises(HTTPException) as refused:
        await apply_project_config_patch(
            db, project=project, patch={"spec_approval": "always", "jira_url": "https://jira.example"},
            actor_user_id=auth_user.id)
    assert refused.value.status_code == 422
    assert refused.value.detail == {"errors": [{
        "code": "project_config_connection_key",
        "message": "Connection fields belong to the Workspace's connector connection, not the project "
                   "config: jira_url."}]}


@pytest.mark.asyncio
async def test_a_partial_model_policy_keeps_the_stored_grant(db, auth_user):
    project = await _project(db, {"model_policy": {"allowed_aliases": ["a"], "denied_aliases": ["b"], "legacy": 1}})
    config = await apply_project_config_patch(
        db, project=project, patch={"model_policy": {"denied_aliases": ["c", "c"]}}, actor_user_id=auth_user.id)
    assert config["model_policy"] == {
        "allowed_aliases": ["a"], "allow_all_admitted_aliases": False, "denied_aliases": ["c"]}


@pytest.mark.asyncio
async def test_sections_merge_one_level_unless_replaced_and_unknown_keys_pass(db, auth_user):
    project = await _project(db, {"tts": {"a": 1}, "stt": {"a": 1}, "custom": {"a": 1}, "kept": True})
    config = await apply_project_config_patch(
        db, project=project, patch={"tts": {"b": 2}, "stt": {"b": 2}, "custom": {"b": 2}, "other": [1]},
        actor_user_id=auth_user.id, replace_keys=frozenset({"stt"}))
    assert config == {"tts": {"a": 1, "b": 2}, "stt": {"b": 2}, "custom": {"a": 1, "b": 2}, "other": [1], "kept": True}


@pytest.mark.asyncio
async def test_an_unchanged_write_is_still_audited(db, auth_user):
    project = await _project(db, {"tts": {"enabled": True}})
    payload = await merge_project_config(
        db, project_id=project.id, patch={"tts": {"enabled": True}}, actor_user_id=auth_user.id)
    assert payload == await get_project_config_payload(db, project_id=project.id)
    assert payload == {"id": project.id, "name": project.name, "config": {"tts": {"enabled": True}}}
    audit = (await db.execute(select(AuditLog).where(AuditLog.resource_id == project.id))).scalar_one()
    assert (audit.action, audit.project_id) == ("admin.project_config.updated", project.id)
    assert audit.details["changed_keys"] == []
    assert (audit.details["patched_keys"], audit.details["project_name"]) == (["tts"], project.name)


@pytest.mark.asyncio
async def test_an_unknown_project_is_not_found(db, auth_user):
    for call in (get_project_config_payload(db, project_id="missing"),
                 merge_project_config(db, project_id="missing", patch={}, actor_user_id=auth_user.id)):
        with pytest.raises(HTTPException) as missing:
            await call
        assert (missing.value.status_code, missing.value.detail) == (404, "Project not found")


def test_the_creation_checks_stay_public():
    refuse_connection_keys({"jira_url": "", "tts": {}})
    assert checked_model_policy({"allow_all_admitted_aliases": True})["allow_all_admitted_aliases"] is True
