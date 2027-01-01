"""A cold start seeds exactly the workflows the installed providers can run, and never rewrites a stored one."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import FlowDefinition, FlowDefinitionVersion, User
from app.services.flow_definitions import seeding
from app.services.flow_definitions.seed_availability import fit_definition, installed_seeds
from app.services.workflow_runs.platform import availability, catalog
from tests.fresh_interpreter_support import run_python_probe

_BACKEND = Path(__file__).resolve().parents[3]
_COLD_START = """
import asyncio, json, sys
import app.connector_registry as registry
keep = set(json.loads(sys.argv[1]))
candidates = registry._candidates
registry._candidates = lambda: (row for row in candidates() if row[0] in keep)
registry.providers.cache_clear()
import app.main
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import StaticPool
from app.bootstrap import seed_database
from app.db import Base
from app.models import FlowDefinition, FlowDefinitionVersion
from app.services.data_access import PlatformMaintenance, set_viewer
from app.services.run_admission.phased_catalog import published_phased_workflows


async def run():
    set_viewer(PlatformMaintenance(reason="cold start test", caller="tests"))
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        await seed_database(db)
        await seed_database(db)  # a restart
        flows = (await db.execute(select(FlowDefinition))).scalars().all()
        versions = (await db.execute(select(FlowDefinitionVersion))).scalars().all()
        offered = await published_phased_workflows(db, project_id=None, include_hidden=True)
        print("PROBE" + json.dumps({
            "seeded": sorted(flow.key for flow in flows),
            "offered": [item["key"] for item in offered],
            "versions": len(versions),
            "valid": all(version.validation_report["valid"] for version in versions),
            "actions": sorted({str((node.get("config") or {}).get("action") or "")
                               for version in versions for node in version.definition_json["nodes"]} - {""}),
            "tools": sorted({tool for version in versions for node in version.definition_json["nodes"]
                             for tool in ((node.get("config") or {}).get("tool_policy") or {}).get("allowlist") or []}),
            "labels": " ".join(str(node.get("label")) for version in versions
                               for node in version.definition_json["nodes"]),
        }))
    await engine.dispose()


asyncio.run(run())
"""
_NEEDS_TICKETS = {"bug-fix-reproduction", "jira-intake-triage", "incident-analysis"}


def _cold_start(tmp_path: Path, *keys: str) -> dict:
    done = run_python_probe(_COLD_START, json.dumps(keys), cwd=_BACKEND, env={
        **os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"})
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(row for row in done.stdout.splitlines() if row.startswith("PROBE"))
    return json.loads(line.removeprefix("PROBE"))


def test_a_cold_start_without_providers_seeds_no_workflow_that_needs_one(tmp_path):
    found = _cold_start(tmp_path)
    assert found["seeded"] == [] and found["offered"] == []


def test_a_repository_provider_alone_gets_delivery_without_tickets_and_pages(tmp_path):
    found = _cold_start(tmp_path, "github")
    assert set(found["seeded"]) == {seed["key"] for seed in seeding.phased_seeds()} - _NEEDS_TICKETS
    assert {"spec-writing", "epic-delivery"} <= set(found["offered"])
    assert found["versions"] == len(found["seeded"]) and found["valid"]
    assert [key for key in found["actions"] if key.startswith(("jira.", "documentation."))] == []
    assert "Confluence" not in found["labels"] and "Jira" not in found["labels"]


def test_tools_of_absent_providers_are_in_no_seeded_phase(tmp_path):
    found = _cold_start(tmp_path, "github", "jira")
    assert _NEEDS_TICKETS <= set(found["seeded"])
    assert "get_jira_ticket" in found["tools"]
    assert [tool for tool in found["tools"] if "servicenow" in tool or tool.startswith("aws_")] == []


def test_a_full_installation_gets_every_seed_unchanged():
    seeds = seeding.phased_seeds()
    assert list(installed_seeds(seeds).values()) == seeds


def _phase(*tools: str) -> dict:
    config = {"tool_policy": {"allowlist": list(tools)}}
    return {"nodes": [{"id": "p", "type": "phase", "config": config}], "edges": []}


def test_an_allowlist_is_narrowed_but_never_emptied():
    fitted, missing = fit_definition(_phase("knowledge_search", "absent_tool"))
    assert missing == [] and fitted["nodes"][0]["config"]["tool_policy"]["allowlist"] == ["knowledge_search"]
    assert fit_definition(_phase("absent_tool"))[1] == ["tools of p"]


def test_a_seed_is_withheld_with_its_follow_up_workflow():
    def seed(key: str, node: dict) -> dict:
        return {"key": key, "definition": {"nodes": [{"id": "n", **node}], "edges": []}}

    lost = seed("lost", {"type": "platform_action", "config": {"action": "absent.write"}})
    parent = seed("parent", {"type": "sub_workflow", "config": {"workflow_key": "lost"}})
    grandparent = seed("grandparent", {"type": "sub_workflow", "config": {"workflow_key": "parent"}})
    own = seed("own", {"type": "sub_workflow", "config": {"workflow_key": "written-by-an-admin"}})
    assert list(installed_seeds([grandparent, parent, lost, own])) == ["own"]


@pytest.fixture
def without_providers(monkeypatch):
    def remove() -> None:
        monkeypatch.setattr(availability, "providers", dict)
        monkeypatch.setattr(catalog, "ACTIONS", {
            key: spec for key, spec in catalog.ACTIONS.items() if key not in catalog.PROVIDER_ACTIONS})
    return remove


async def _stored(db) -> tuple[list, list]:
    flows = (await db.execute(select(FlowDefinition).order_by(FlowDefinition.id))).scalars().all()
    versions = (await db.execute(select(FlowDefinitionVersion).order_by(FlowDefinitionVersion.id))).scalars().all()
    return ([(row.id, row.status, row.is_active, row.current_version_id, row.updated_at) for row in flows],
            [(row.id, row.status, row.definition_json, row.runtime_settings) for row in versions])


@pytest.mark.asyncio
async def test_removing_the_providers_keeps_every_stored_workflow(db, without_providers):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    await seeding.seed_phased_workflows(db, admin_user=admin)
    before = await _stored(db)
    without_providers()
    counts = await seeding.seed_phased_workflows(db, admin_user=admin)
    assert (counts["created"], counts["updated"], counts["unchanged"]) == (0, 0, len(seeding.phased_seeds()))
    assert await _stored(db) == before
