"""Each public flow module works in a process that loaded only that module: no ``app.main``, nothing bound at start."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
# The entry module is imported first and alone; models and the database come after it.
PROLOGUE = """
import asyncio
import sys
import {entry} as entry
assert "app.main" not in sys.modules and "app.worker_main" not in sys.modules
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import StaticPool
from app.db import Base
from app.models import FlowDefinition, FlowDefinitionVersion, User
from app.services.data_access import PlatformMaintenance, set_viewer

START = {{"id": "start", "type": "start", "label": "Start", "config": {{}}}}
END = {{"id": "end", "type": "outcome", "label": "Done", "config": {{"outcome": "done"}}}}
PHASED = {{"execution_kind": "phased", "nodes": [START, END],
          "edges": [{{"id": "e", "source_node_id": "start", "target_node_id": "end"}}]}}
POSTS = {{**PHASED, "nodes": [START, END, {{"id": "post", "type": "platform_action", "config": {{
    "action": "channel.post", "params": {{"target": "nowhere"}}}}}}]}}


async def refusal(call):
    try:
        await call
    except HTTPException as error:
        return error
    raise AssertionError("not refused")


async def run(scenario):
    set_viewer(PlatformMaintenance(reason="fresh process test", caller="tests"))
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        people = [User(username=name, email=f"{{name}}@example.com", password_hash="x", is_active=True)
                  for name in ("author", "second")]
        db.add_all(people)
        await db.flush()
        await scenario(db, *people)
    await engine.dispose()
    assert "app.main" not in sys.modules and "app.worker_main" not in sys.modules
    print("scenario done")
"""
PUBLISH = """
async def scenario(db, author, second):
    async def draft(key, definition):
        made = await entry.create_flow_definition(db, current_user=author, payload={
            "key": key, "name": key, "definition": definition})
        return made["versions"][0]["id"]

    async def publish(version_id, user, **options):
        return await entry.publish_flow_definition_version(db, version_id=version_id, current_user=user, **options)

    version_id = await draft("plain", PHASED)
    own = await refusal(publish(version_id, author))
    assert (own.status_code, own.detail["reason"]) == (409, "workflow_four_eyes")
    assert (await publish(version_id, second))["status"] == "published"
    posting = await refusal(publish(await draft("posting", POSTS), second))
    assert posting.status_code == 422
    assert "post_target_unknown" in [error["code"] for error in posting.detail["errors"]]


asyncio.run(run(scenario))
"""
SAVE_DRAFT = """
async def scenario(db, author, _second):
    flow = FlowDefinition(key="plain", name="Plain", status="draft", is_active=True, created_by=author.id)
    db.add(flow)
    await db.flush()
    first = FlowDefinitionVersion(flow_id=flow.id, version=1, status="draft", definition_json=PHASED,
                                  created_by=author.id)
    db.add(first)
    await db.flush()
    saved = await entry.save_flow_draft(db, flow_id=flow.id, current_user=author, payload={
        "expected_latest_version_id": first.id, "definition": PHASED, "name": "Renamed"})
    assert saved["name"] == "Renamed"
    assert sorted(version["version"] for version in saved["versions"]) == [1, 2]
    assert entry.draft_may_be_invalid(PHASED) and not entry.draft_may_be_invalid({})


asyncio.run(run(scenario))
"""
SEED = """
async def scenario(db, author, _second):
    from app.services.platform_agents.seeding import seed_platform_agents

    await seed_platform_agents(db, admin_user=author)  # the shipped phases name these agents
    counts =await entry.seed_phased_workflows(db, admin_user=author)
    assert counts["created"] == len(entry.phased_seeds())
    again = await entry.seed_phased_workflows(db, admin_user=author)
    assert (again["created"], again["updated"], again["unchanged"]) == (0, 0, counts["created"])


asyncio.run(run(scenario))
"""
EDIT = """
async def scenario(db, author, _second):
    made = await entry.create_phased_workflow(db, user=author, body={"title": "Plain"})
    assert (made["version"], made["can_publish"]) == (1, False)
    saved = await entry.save_phased_definition(db, made["flow_id"], user=author, body={
        "base_version_id": made["version_id"], "definition": PHASED, "title": "Renamed"})
    assert (saved["title"], saved["version"]) == ("Renamed", 2)
    stale = await refusal(entry.save_phased_layout(db, made["flow_id"], user=author, body={
        "base_version_id": made["version_id"]}))
    assert (stale.status_code, stale.detail["code"]) == (409, "stale_base_version")


asyncio.run(run(scenario))
"""


def _run_fresh(entry: str, scenario: str) -> None:
    done = subprocess.run([sys.executable, "-c", PROLOGUE.format(entry=entry) + scenario], cwd=BACKEND,
                          capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.splitlines()[-1] == "scenario done"


def test_flow_definitions_alone_publishes_under_four_eyes_and_the_post_rule():
    _run_fresh("app.services.flow_definitions", PUBLISH)


def test_flow_draft_service_alone_saves_a_draft():
    _run_fresh("app.services.flow_draft_service", SAVE_DRAFT)


def test_seeding_alone_publishes_the_shipped_workflows():
    _run_fresh("app.services.flow_definitions.seeding", SEED)


def test_the_phased_editor_alone_creates_and_saves_a_draft():
    _run_fresh("app.services.flow_definitions.phased_editor", EDIT)
