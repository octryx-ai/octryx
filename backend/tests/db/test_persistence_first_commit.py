"""A process that has only just loaded the models: its first commit already emits events, counts rows, hides foreign rows
and asks the live policy list. Each case runs in an interpreter of its own, where no other test loaded anything."""

from __future__ import annotations

import json
import os
from pathlib import Path

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[2]

_SETUP = """
import asyncio, json, sys, uuid

from sqlalchemy import select

from app import models
from app.db import async_engine, async_session_factory, init_db


def loaded(prefix):
    return sorted(name for name in sys.modules if name == prefix or name.startswith(prefix + "."))


async def add_target(db, model_id):
    provider = models.LLMProvider(name=f"p-{uuid.uuid4().hex[:6]}", driver="bedrock_api", display_name="P")
    config = models.ControlPlaneConfig(name=f"c-{uuid.uuid4().hex[:6]}")
    db.add_all([provider, config])
    await db.flush()
    db.add(models.ControlPlaneRuntimeTarget(config_id=config.id, provider_id=provider.id, model_id=model_id))
    await db.commit()
    row = (await db.execute(select(models.LLMModel).where(models.LLMModel.provider_id == provider.id))).scalar_one()
    return row.capabilities_json["coding"]


def run(main):
    async def whole():
        await init_db()
        try:
            return await main()
        finally:
            await async_engine.dispose()

    print("PROBE " + json.dumps(asyncio.run(whole())))
"""

_FIRST_COMMIT = _SETUP + """
async def main():
    from app.data_viewer import ViewerNotSetError, as_viewer

    async with async_session_factory() as db:
        user = models.User(username="first", email="first@example.test", password_hash="x")
        project = models.Project(name="First")
        db.add_all([user, project])
        await db.flush()
        item = models.WorkItem(project_id=project.id, source_type="platform", source_key="W-1", title="First item")
        db.add_all([item, models.Session(user_id=user.id, project_id=project.id, origin="chat")])
        await db.commit()

        from app.services.observability import agent_metrics

        sessions = sum(agent_metrics.SESSIONS.series.values())
        try:
            await db.execute(select(models.WorkItem))
            unfiltered = True
        except ViewerNotSetError:
            unfiltered = False
        with as_viewer(user.id):
            events = (await db.execute(select(models.TriggerEvent.type, models.TriggerEvent.subject_id))).all()
        return {"events": [[type_, subject == item.id] for type_, subject in events], "sessions": sessions,
                "unfiltered": unfiltered}


run(main)
"""

_SEED_WITHOUT_OWNER = _SETUP + """
async def main():
    from app.data_viewer import as_viewer

    async with async_session_factory() as db:
        with as_viewer(None):
            weak, strong = await add_target(db, "claude-haiku-4.5"), await add_target(db, "claude-opus-4")
    return {"weak": weak, "strong": strong, "policy_lists": loaded("app.services.policy_lists")}


run(main)
"""

_LIVE_LIST = _SETUP + """
async def main():
    from dataclasses import replace

    from app.data_viewer import as_viewer
    from app.services.model_family_policy import is_weak_coding_model_family

    seen = {}
    async with async_session_factory() as db:
        with as_viewer(None):
            seen["before_the_owner_loads"] = await add_target(db, "acme-tiny-1")

            from app.services.policy_lists import live

            record = {"version": 2, "origin": "admin", "values": ["acme-tiny"]}
            db.add(models.SystemConfig(key="policy.weak_coding_model_families", value=json.dumps(record)))
            await db.commit()
            seen["stored_but_not_refreshed"] = await add_target(db, "acme-tiny-2")
            await live.refresh_live_policy_lists(db)
            seen["refreshed"] = await add_target(db, "acme-tiny-3")
            seen["seed_family_after_refresh"] = await add_target(db, "claude-haiku-4.5")
            live._live = replace(live.live_policy_lists(), weak_coding_model_families=("swapped",))
            seen["swapped"] = [is_weak_coding_model_family(name) for name in ("swapped-1", "acme-tiny-4")]
            live.reset_live_policy_lists()
            seen["reset"] = [is_weak_coding_model_family(name) for name in ("swapped-1", "acme-tiny-4", "haiku")]
    return seen


run(main)
"""


_FOREIGN_ROWS = _SETUP + """
async def main():
    from sqlalchemy import text

    from app.services.data_access import as_viewer, current_viewer, platform_maintenance
    from app.services.data_access.read_filter import HiddenWorkspaceError, UnfilteredReadError
    from app.services.data_access.read_filter import require_visible_workspace

    seen = {}
    async with async_session_factory() as db:
        owner, other = (models.User(username=name, email=f"{name}@example.test", password_hash="x")
                        for name in ("owner", "other"))
        db.add_all([owner, other])
        await db.flush()
        private = models.Project(name="Private", access_mode="private", owner_user_id=owner.id)
        db.add(private)
        await db.flush()
        chat = models.Session(user_id=owner.id, project_id=private.id, origin="chat")
        db.add(chat)
        await db.commit()
        chat_id, private_id = chat.id, private.id
        db.expunge_all()
        with as_viewer(owner.id):
            seen["owner"] = await db.get(models.Session, chat_id) is not None
        db.expunge_all()
        with as_viewer(other.id):
            seen["other"] = await db.get(models.Session, chat_id) is not None
            for name, refused, read in (
                    ("create", HiddenWorkspaceError, lambda: require_visible_workspace(db, private_id)),
                    ("text", UnfilteredReadError, lambda: db.execute(text("SELECT id FROM sessions"))),
                    ("core", UnfilteredReadError, lambda: db.execute(select(models.Session.__table__.c.id)))):
                try:
                    await read()
                    seen[name] = "read"
                except refused:
                    seen[name] = "refused"
            async with platform_maintenance("probe"):
                seen["maintenance"] = [await db.get(models.Session, chat_id) is not None, current_viewer().caller]
                audited = (await db.execute(select(models.AuditLog.user_id).where(
                    models.AuditLog.action == "platform.maintenance_read"))).scalars().all()
                seen["audited"] = audited == [other.id]
            seen["after_maintenance"] = await db.get(models.Session, chat_id) is not None
    return seen


run(main)
"""


def _probe(code: str, directory: Path) -> dict:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{directory / 'probe.db'}"}
    result = run_python_probe(code, cwd=BACKEND, env=env)
    assert result.returncode == 0, result.stderr[-3000:]
    [line] = [line for line in result.stdout.splitlines() if line.startswith("PROBE ")]
    return json.loads(line.removeprefix("PROBE "))


def test_the_first_commit_emits_the_work_item_event_counts_the_session_and_reads_filtered(tmp_path):
    assert _probe(_FIRST_COMMIT, tmp_path) == {
        "events": [["work_item.created", True]], "sessions": 1, "unfiltered": False}


def test_a_foreign_private_row_stays_hidden_and_maintenance_sees_it_only_while_audited(tmp_path):
    assert _probe(_FOREIGN_ROWS, tmp_path) == {
        "owner": True, "other": False, "create": "refused", "text": "refused", "core": "refused",
        "maintenance": [True, "__main__.main"], "audited": True, "after_maintenance": False}


def test_a_process_that_never_loads_the_policy_lists_writes_the_seeded_coding_capability(tmp_path):
    assert _probe(_SEED_WITHOUT_OWNER, tmp_path) == {"weak": False, "strong": True, "policy_lists": []}


def test_a_new_catalog_row_follows_the_refreshed_swapped_and_reset_live_list(tmp_path):
    assert _probe(_LIVE_LIST, tmp_path) == {
        "before_the_owner_loads": True,
        "stored_but_not_refreshed": True,
        "refreshed": False,
        "seed_family_after_refresh": True,
        "swapped": [True, False],
        "reset": [False, False, True],
    }


def test_the_database_and_the_viewer_load_without_the_services_that_use_them(tmp_path):
    code = """
import json, sys

import app.data_viewer
before = [name for name in sys.modules if name.startswith(("app.db", "app.models", "app.services"))]
import app.db
print("PROBE " + json.dumps({"viewer_loads": before, "data_access": [
    name for name in sys.modules if name.startswith(("app.services.data_access", "app.services.policy_lists"))]}))
"""
    assert _probe(code, tmp_path) == {"viewer_loads": [], "data_access": []}


def test_init_db_alone_registers_the_models_and_creates_their_tables(tmp_path):
    code = """
import asyncio, json, sys

from sqlalchemy import inspect

from app.db import Base, async_engine, init_db


def loaded():
    return sorted(name for name in sys.modules if name in ("app.models", "app.mash"))


async def main():
    before = loaded()
    await init_db()
    async with async_engine.connect() as connection:
        tables = set(await connection.run_sync(lambda sync: inspect(sync).get_table_names()))
    await async_engine.dispose()
    return {"before": before, "after": loaded(), "missing": sorted(set(Base.metadata.tables) - tables),
            "work_items": "work_items" in tables}


print("PROBE " + json.dumps(asyncio.run(main())))
"""
    assert _probe(code, tmp_path) == {"before": [], "after": ["app.models"], "missing": [], "work_items": True}


def test_the_services_share_the_one_viewer_and_filter_of_the_database():
    from app import data_viewer
    from app.db import read_filter as database_filter
    from app.services import data_access
    from app.services.data_access import read_filter, reviewed_sql

    assert data_access.Viewer is data_viewer.Viewer and data_access.current_viewer is data_viewer.current_viewer
    assert read_filter.UnfilteredReadError is database_filter.UnfilteredReadError
    assert reviewed_sql.TEXT_SQL_MODULES is database_filter.TEXT_SQL_MODULES
