"""Work scope, session type, repository identity and triage key come from their neutral owners."""

from __future__ import annotations

import pytest

from app.services import (
    inbound_alert_contracts,
    mcp_external_session,
    registered_repositories,
    repository_identity,
    repository_remote,
    work_item_scope,
)
from app.services.attention import jobs
from app.services.gateway_contract import agent as contract
from app.services.inbound_alerts import targets
from app.services.knowledge.sources.repository_snapshot import remote
from app.services.knowledge.sources.sync import git_config
from app.services.linked_accounts import verification
from app.services.linked_accounts.contract import LinkedAccountError
from app.services.secure_work import coding_run, platform_item_sessions, session_handover
from app.services.secure_work.repositories import knowledge_source, record
from app.services.workflow_checks import evidence_families
from app.services.workflow_run_contracts import triage_routes
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

REMOVED = (
    ("app.services.attention", "app.services.secure_work"),
    ("app.services.inbound_alerts", "app.services.secure_work"),
    ("app.services.inbound_alerts", "app.services.workflow_checks"),
    ("app.services.linked_accounts", "app.services.secure_work"),
    ("app.services.linked_accounts", "app.tools"),
    ("app.services.secure_work", "app.services.knowledge"),
    ("app.services.secure_work", "app.services.mcp_external_session"),
    ("app.services.secure_work", "app.services.work_item_analysis"),
    ("app.services.secure_work", "app.services.workflow_runs"),
    ("app.services.secure_work", "app.tools"),
)


def _module(path: str) -> str:
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def test_the_removed_edges_stay_removed():
    packages = {package for edge in REMOVED for package in edge}
    sources = {path: text for path, text in app_sources().items() if package_of(_module(path)) in packages}
    graph, _private = python_edges(index_sources(sources))
    assert packages <= graph.keys()
    assert [(source, target) for source, target in REMOVED if target in graph[source]] == []


def test_the_consumers_use_the_owners_objects():
    assert jobs.work_scope_project_ids is work_item_scope.work_scope_project_ids
    assert verification.work_scope_project_ids is work_item_scope.work_scope_project_ids
    assert record.record_path is repository_identity.record_path
    assert knowledge_source.SNAPSHOT_PROVIDER is repository_identity.SNAPSHOT_PROVIDER
    assert coding_run.TRIAGE_WORKFLOW_KEY is triage_routes.TRIAGE_WORKFLOW_KEY
    assert knowledge_source.parse_remote is remote.parse_remote is repository_remote.parse_remote
    assert git_config.ACCESS_MODES is registered_repositories.ACCESS_MODES
    assert evidence_families.FAMILIES is targets.EVIDENCE_FAMILIES is inbound_alert_contracts.EVIDENCE_FAMILIES


def test_work_looks_for_the_session_type_that_the_ingest_stores():
    stored = mcp_external_session.EXTERNAL_AGENT_TYPE
    assert contract.EXTERNAL_AGENT_TYPE == stored
    assert session_handover.EXTERNAL_AGENT_TYPE == platform_item_sessions.EXTERNAL_AGENT_TYPE == stored


@pytest.mark.asyncio
async def test_a_foreign_workspace_is_answered_like_an_unknown_one(monkeypatch):
    async def scope(_db, _user):
        return {"own"}

    monkeypatch.setattr(verification, "work_scope_project_ids", scope)
    await verification._scope_check(None, None, "own")
    with pytest.raises(LinkedAccountError) as refused:
        await verification._scope_check(None, None, "foreign")
    assert (refused.value.code, refused.value.status) == ("project_not_found", 404)
    with pytest.raises(LinkedAccountError) as missing:
        await verification._scope_check(None, None, " ")
    assert missing.value.code == "workspace_required"
