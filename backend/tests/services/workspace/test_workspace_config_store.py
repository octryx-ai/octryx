"""The Workspace config store writes with the caller's normalizer and stays below every package that writes config."""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import AuditLog, Project
from app.services.admin.project import admin_project_config_service
from app.services.agent_gateway.policy_keys import AGENT_GATEWAY_POLICY_CONFIG_KEY
from app.services.agent_gateway.policy_normalize import normalize_agent_gateway_policy
from app.services.model_access.policy import MODEL_POLICY_CONFIG_KEY
from app.services.model_gateway.data_policy import DATA_POLICY_CONFIG_KEY
from app.services.standing_approvals.tool_rules import STANDING_TOOL_APPROVALS_CONFIG_KEY
from app.services.tool_approval_policy import APPROVAL_POLICY_CONFIG_KEY
from app.services.tool_config.connection_fields import connection_identity_keys
from app.services.work_item_analysis.settings import CONFIG_KEY as WORK_ITEM_ANALYSIS_CONFIG_KEY
from app.services.workspace_config import refusals, store
from app.services.workspace_config.sections import LOWER_SECTION_NORMALIZERS, normalize_triage_routing_section
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import graph_debt, python_edges

BACKEND = Path(__file__).resolve().parents[3]
LOWER = "app.services.workspace_config"
ADMIN = "app.services.admin"


def _module(path: str) -> str:
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


async def _project(db, config) -> Project:
    project = Project(id=str(uuid.uuid4()), name=f"config-store-{uuid.uuid4()}", config=config)
    db.add(project)
    await db.commit()
    return project


@pytest.mark.asyncio
async def test_the_callers_normalizer_gets_the_merged_and_the_stored_value(db, auth_user):
    project = await _project(db, {"one": {"a": 1}, "two": {"a": 1}, "kept": 1})
    seen = []

    def normalize(key, value, stored):
        seen.append((key, value, stored))
        return {"normalized": key}

    config = await store.write_project_config(
        db, project=project, patch={"one": {"b": 2}, "two": {"b": 2}}, actor_user_id=auth_user.id,
        normalize=normalize, replace_keys=frozenset({"two"}))
    assert seen == [("one", {"a": 1, "b": 2}, {"a": 1}), ("two", {"b": 2}, {"a": 1})]
    assert config == project.config == {"one": {"normalized": "one"}, "two": {"normalized": "two"}, "kept": 1}


@pytest.mark.asyncio
async def test_a_refusing_normalizer_leaves_project_and_audit_untouched(db, auth_user):
    project = await _project(db, {"one": 1})

    def refuse(key, value, stored):
        raise ValueError(key)

    with pytest.raises(ValueError, match="one"):
        await store.write_project_config(
            db, project=project, patch={"one": 2}, actor_user_id=auth_user.id, normalize=refuse)
    await db.flush()
    assert project.config == {"one": 1}
    assert (await db.execute(select(AuditLog).where(AuditLog.resource_id == project.id))).all() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("key", "stored", "value", "normalize"), [
    (AGENT_GATEWAY_POLICY_CONFIG_KEY, {"client_permissions": {"deny": ["Bash(rm:*)"], "ask": []}},
     {"session_budget": {"per_user_daily_usd": 5}}, normalize_agent_gateway_policy),
    ("triage_routing", {"routes": {"bug": "a"}}, {"routes": {"feature": "b"}}, normalize_triage_routing_section),
])
async def test_an_owner_write_equals_the_admin_write(db, auth_user, key, stored, value, normalize):
    by_admin, by_owner = await _project(db, {key: stored}), await _project(db, {key: stored})
    await admin_project_config_service.apply_project_config_patch(
        db, project=by_admin, patch={key: value}, actor_user_id=auth_user.id)
    await store.write_project_config(
        db, project=by_owner, patch={key: value}, actor_user_id=auth_user.id,
        normalize=lambda _key, merged, _stored: normalize(merged))
    await db.flush()
    assert by_owner.config == by_admin.config
    audits = [(await db.execute(select(AuditLog).where(AuditLog.resource_id == item.id))).scalar_one()
              for item in (by_admin, by_owner)]
    own = {"project_id", "project_name"}
    first, second = ({name: item for name, item in audit.details.items() if name not in own} for audit in audits)
    assert first == second
    assert audits[0].action == audits[1].action


def test_no_owner_section_key_is_a_connection_key():
    # So a write of these fixed keys needs no connection-key check of its own.
    owned = {AGENT_GATEWAY_POLICY_CONFIG_KEY, DATA_POLICY_CONFIG_KEY, MODEL_POLICY_CONFIG_KEY,
             STANDING_TOOL_APPROVALS_CONFIG_KEY, APPROVAL_POLICY_CONFIG_KEY, WORK_ITEM_ANALYSIS_CONFIG_KEY,
             "runtime_policy", "model_task_overrides", "corp_identity_profile_id", *LOWER_SECTION_NORMALIZERS}
    assert not owned & connection_identity_keys()


def test_the_admin_service_offers_the_same_objects():
    assert admin_project_config_service.get_project_config_payload is store.get_project_config_payload
    assert admin_project_config_service.CODE_CONNECTION_KEY_REFUSED is refusals.CODE_CONNECTION_KEY_REFUSED


def test_a_lower_section_refuses_with_its_coded_answer():
    with pytest.raises(HTTPException) as refused:
        normalize_triage_routing_section({"nope": 1})
    assert refused.value.status_code == 400
    assert refused.value.detail == {"errors": [{"code": "unknown_key", "field": "triage_routing.nope"}]}


def test_the_store_and_everything_it_reaches_is_outside_every_package_cycle():
    # Every cycle through a package lies in what that package reaches, so only those packages are parsed; the others
    # stay as empty modules to keep their names resolvable.
    sources = app_sources()
    reached, wanted = set(), {LOWER}
    while reached != wanted:
        reached = set(wanted)
        graph, private = python_edges(index_sources({
            path: text if package_of(_module(path)) in reached else "" for path, text in sources.items()}))
        wanted |= {target for package in reached for target in graph[package]}
    assert graph[LOWER] == {"app.models", "app.services.audit_trail", "app.services.workflow_run_contracts",
                            "app.tool_contracts"}
    assert ADMIN not in reached
    assert graph_debt(graph) == set()
    assert not [item for item in private if LOWER in item]


def test_the_store_loads_without_the_admin_package():
    code = (f"import sys, {LOWER}.store, {LOWER}.sections, {LOWER}.refusals\n"
            f"print([m for m in sys.modules if m == '{ADMIN}' or m.startswith('{ADMIN}.')])")
    result = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "[]"
