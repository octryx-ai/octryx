"""A model policy submitted with a new Workspace is what the Workspace stores: creation never widens it."""

from __future__ import annotations

import copy

import pytest
from sqlalchemy import select

from app.models import AuditLog, Project, WorkspacePolicy
from app.services.model_access.policy import model_alias_access_decision
from app.services.workspace_models.store import read_models
from tests.model_gateway.conftest import gateway_config, gateway_provider

pytestmark = pytest.mark.asyncio

ROUTE = "/api/v1/projects"
GENERAL, SECURE, BASELINE = "octryx-general", "octryx-secure", "baseline-model"
ALL = {GENERAL, SECURE, BASELINE}  # every alias the gateway fixture admits


@pytest.fixture
async def gateway(db):
    config = gateway_config()
    aliases = config["litellm_gateway"]["aliases"]
    aliases[SECURE] = {**copy.deepcopy(aliases[GENERAL]), "data_policy_class": "confidential"}
    db.add(gateway_provider(config_json=config, display_name="Company gateway"))
    await db.commit()


async def _create(client, auth_headers, name: str, config: dict | None):
    return await client.post(ROUTE, headers=auth_headers, json={"name": name, "config": config})


async def _stored_config(db, project_id: str) -> dict:
    # A column read: the stored JSON, not the instance the request left in the session.
    return (await db.execute(select(Project.config).where(Project.id == project_id))).scalar_one()


def _granted(config: dict) -> set[str]:
    return {alias for alias in ALL if model_alias_access_decision(alias, config).allowed}


@pytest.mark.parametrize(("policy", "granted"), [
    ({"allowed_aliases": [SECURE]}, {SECURE}),
    ({"allowed_aliases": [f" {SECURE} ", SECURE], "allow_all_admitted_aliases": False}, {SECURE}),
    ({"allow_all_admitted_aliases": True, "denied_aliases": [SECURE]}, ALL - {SECURE}),
    ({"allow_all_admitted_aliases": True}, ALL),
    ({"allowed_aliases": []}, set()),
    ({"denied_aliases": [SECURE]}, set()),
    ({}, set()),
], ids=["one-alias", "untrimmed", "all-but-one", "explicit-all", "empty-list", "only-denied", "empty-policy"])
async def test_a_submitted_policy_is_stored_with_exactly_its_grant(client, auth_headers, db, gateway, policy, granted):
    response = await _create(client, auth_headers, "explicit-policy", {
        "data_policy": {"classification": "internal"}, "model_policy": policy})
    assert response.status_code == 200, response.text
    project_id = response.json()["id"]

    config = await _stored_config(db, project_id)
    assert _granted(config) == granted
    assert config["model_policy"] == response.json()["config"]["model_policy"] == {
        "allowed_aliases": list(dict.fromkeys(alias.strip() for alias in policy.get("allowed_aliases", []))),
        "allow_all_admitted_aliases": policy.get("allow_all_admitted_aliases", False),
        "denied_aliases": policy.get("denied_aliases", []),
    }
    # The Models page shows the same grant, and reading it widens nothing.
    allowed = {row["key"] for row in (await read_models(db, project_id))["models"] if row["gateway"] and row["allowed"]}
    assert allowed == granted
    assert _granted(await _stored_config(db, project_id)) == granted
    # No second write by the "all cleared" grant; the submitted grant is what the audit trail holds.
    [audit] = (await db.execute(select(AuditLog).where(
        AuditLog.resource_id == project_id, AuditLog.action == "admin.workspace.models_updated"))).scalars()
    assert audit.details["after"] == {"model_policy": config["model_policy"]}


@pytest.mark.parametrize("config", [None, {}, {"data_policy": {"classification": "internal"}}])
async def test_without_a_submitted_policy_every_cleared_model_is_granted(client, auth_headers, db, gateway, config):
    response = await _create(client, auth_headers, "default-policy", config)
    assert response.status_code == 200, response.text
    project_id = response.json()["id"]
    assert _granted(await _stored_config(db, project_id)) == ALL
    runtime_policy = (await db.execute(select(WorkspacePolicy.runtime_policy).where(
        WorkspacePolicy.workspace_id == project_id))).scalar_one()
    assert runtime_policy["runtime_assignment_mode"] == "all_installed"


@pytest.mark.parametrize(("policy", "field"), [
    (None, "model_policy"),
    ([], "model_policy"),
    ("all", "model_policy"),
    ({"allowed_alias": [SECURE]}, "model_policy.allowed_alias"),
    ({"allowed_aliases": SECURE}, "model_policy.allowed_aliases"),
    ({"allowed_aliases": [SECURE, " "]}, "model_policy.allowed_aliases"),
    ({"allow_all_admitted_aliases": True, "denied_aliases": SECURE}, "model_policy.denied_aliases"),
    ({"allow_all_admitted_aliases": True, "denied_aliases": [7]}, "model_policy.denied_aliases"),
    ({"allow_all_admitted_aliases": "false"}, "model_policy.allow_all_admitted_aliases"),
    ({"allow_all_admitted_aliases": None}, "model_policy.allow_all_admitted_aliases"),
])
async def test_an_unreadable_policy_is_refused_and_creates_no_workspace(client, auth_headers, db, policy, field):
    # A stored null reads as "every admitted alias" and an unreadable denial as none, so neither may be stored.
    response = await _create(client, auth_headers, "unreadable-policy", {"model_policy": policy})
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == {"errors": [{"code": "model_policy_invalid", "field": field}]}
    assert (await db.execute(select(Project.id).where(Project.name == "unreadable-policy"))).first() is None
