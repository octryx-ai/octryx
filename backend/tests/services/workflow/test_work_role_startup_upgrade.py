"""The platform start brings the role catalog of the migrations up to date: on a fresh install and on an existing one,
once, and without ever extending a role an admin adapted. Only the real startup seeds here."""
from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

import app.bootstrap as bootstrap
from app.models.runtime.work_role_model import WorkRole
from app.services.data_access import platform_maintenance
from app.services.work_role_model.errors import WorkRoleError
from app.services.work_role_model.seeds import SEED_FUNCTIONS, SEED_ROLES
from app.services.work_role_seeds import seeding
from app.services.work_role_seeds.seeding import upgrade_seed_catalog
from tests.alembic_model_parity_support import (
    DIALECTS,
    ScratchDatabase,
    migrated_database,
    requires_postgres,
    scratch_database,
)
from tests.support.work_role_startup_support import (
    MIGRATED,
    NEW_FUNCTIONS,
    SEEDED,
    Factory,
    as_before_the_upgrade,
    backend_pid,
    edit_engineer,
    execute_sql,
    recorded_upgrades,
    role_links,
    run_scenario,
    running,
    start_platform,
    stored_rows,
    wait_blocked_by,
)

UPGRADED = {"engineer": NEW_FUNCTIONS - {"design_trace_sync"}, "workspace_admin": NEW_FUNCTIONS}


@pytest.fixture(scope="module", params=DIALECTS)
def template(request, tmp_path_factory) -> Iterator[ScratchDatabase]:
    with migrated_database(request.param, tmp_path_factory.mktemp("role-startup")) as database:
        yield database


@pytest.fixture
def database(template: ScratchDatabase, tmp_path: Path) -> Iterator[ScratchDatabase]:
    with scratch_database(template.dialect, tmp_path, template=template) as copy:
        yield copy


@pytest.fixture(scope="module")
def postgres_template(tmp_path_factory) -> Iterator[ScratchDatabase]:
    with migrated_database("postgresql", tmp_path_factory.mktemp("role-startup-pg")) as database:
        yield database


@pytest.fixture
def postgres(postgres_template: ScratchDatabase, tmp_path: Path) -> Iterator[ScratchDatabase]:
    with scratch_database("postgresql", tmp_path, template=postgres_template) as copy:
        yield copy


def test_a_fresh_install_starts_with_exactly_the_seed_catalog(database: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        migrated = await role_links(factory)
        await start_platform(factory)
        functions = await stored_rows(factory, "SELECT key, name, description, tools_json FROM work_role_functions "
                                               "WHERE built_in ORDER BY key")
        roles = await stored_rows(factory, "SELECT key, name, description FROM work_roles WHERE built_in ORDER BY key")
        return migrated, await role_links(factory), functions, roles

    migrated, links, functions, roles = run_scenario(database, scenario)
    assert migrated == MIGRATED and links == SEEDED
    legacy = {"product_manager", "engineer", "sre", "incident_lead", "support_agent", "agile_lead", "doc_owner"}
    assert legacy <= set(links)
    assert [(key, name, description, json.loads(tools) if isinstance(tools, str) else tools)
            for key, name, description, tools in functions] == sorted(
        (seed.key, seed.name, seed.description, list(seed.tools)) for seed in SEED_FUNCTIONS)
    assert roles == sorted((seed.key, seed.name, seed.description) for seed in SEED_ROLES)


def test_a_restart_changes_nothing_and_the_upgrade_is_audited_once(database: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        await start_platform(factory)
        first = await role_links(factory), await stored_rows(factory, "SELECT key, version FROM work_roles ORDER BY key")
        await start_platform(factory)
        second = await role_links(factory), await stored_rows(factory, "SELECT key, version FROM work_roles ORDER BY key")
        return first, second, await recorded_upgrades(factory)

    first, second, upgrades = run_scenario(database, scenario)
    assert first == second
    assert {key for key, version in second[1] if version == 2} == set(UPGRADED)
    assert upgrades == [("Developer", None), ("Workspace admin", None)]


def test_an_adapted_role_and_a_deleted_role_stay_as_the_admin_left_them(database: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        await execute_sql(
            factory, "UPDATE work_roles SET version = 2, description = 'Ours' WHERE key = 'engineer'",
            "DELETE FROM work_role_function_links WHERE role_id = (SELECT id FROM work_roles WHERE key = 'viewer')",
            "DELETE FROM work_roles WHERE key = 'viewer'")
        await start_platform(factory)
        return await role_links(factory), await stored_rows(factory, "SELECT key FROM work_roles")

    links, roles = run_scenario(database, scenario)
    assert links["engineer"] == MIGRATED["engineer"] and links["workspace_admin"] == SEEDED["workspace_admin"]
    assert ("viewer",) not in roles and len(roles) == len(SEED_ROLES) - 1


def test_a_deleted_upgraded_role_and_a_deleted_grant_do_not_come_back(database: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        await start_platform(factory)
        await execute_sql(
            factory,
            "DELETE FROM work_role_function_links WHERE function_id IN "
            "(SELECT id FROM work_role_functions WHERE key = 'code_checkpoints')",
            "DELETE FROM work_role_functions WHERE key = 'code_checkpoints'",
            "DELETE FROM work_role_function_links WHERE role_id = "
            "(SELECT id FROM work_roles WHERE key = 'workspace_admin')",
            "DELETE FROM work_roles WHERE key = 'workspace_admin'")
        await start_platform(factory)
        return await role_links(factory)

    links = run_scenario(database, scenario)
    assert "workspace_admin" not in links
    assert links["engineer"] == SEEDED["engineer"] - {"code_checkpoints"}


def test_a_failed_start_leaves_no_partial_upgrade(database: ScratchDatabase, monkeypatch) -> None:
    async def broken(db: AsyncSession) -> None:
        await upgrade_seed_catalog(db)
        raise RuntimeError("seeding broke")

    async def scenario(factory: Factory):
        with monkeypatch.context() as patch:
            patch.setattr(bootstrap, "upgrade_seed_catalog", broken)
            with pytest.raises(RuntimeError, match="seeding broke"):
                await start_platform(factory)
        failed = await role_links(factory)
        await start_platform(factory)
        return failed, await role_links(factory)

    failed, recovered = run_scenario(database, scenario)
    assert failed == MIGRATED and recovered == SEEDED


def test_a_start_without_the_catalog_lock_extends_nothing_and_the_next_one_does(
        database: ScratchDatabase, monkeypatch) -> None:
    async def unavailable(_db: AsyncSession) -> bool:
        return False

    async def scenario(factory: Factory):
        with monkeypatch.context() as patch:
            patch.setattr(seeding, "lock_role_catalog", unavailable)
            await start_platform(factory)
        skipped = await role_links(factory), await recorded_upgrades(factory)
        await start_platform(factory)
        return skipped, await role_links(factory)

    skipped, links = run_scenario(database, scenario)
    assert skipped == (MIGRATED, []) and links == SEEDED


def test_what_changed_while_the_start_waited_for_the_lock_is_decided_again(
        database: ScratchDatabase, monkeypatch) -> None:
    async def edited_meanwhile(db: AsyncSession) -> bool:
        await db.execute(update(WorkRole).where(WorkRole.key == "engineer").values(
            command_policy_json={"allow": [], "deny": ["git push*"]}, version=2),
            execution_options={"synchronize_session": False})
        return True

    async def scenario(factory: Factory):
        monkeypatch.setattr(seeding, "lock_role_catalog", edited_meanwhile)
        await start_platform(factory)
        return await role_links(factory)

    links = run_scenario(database, scenario)
    assert links["engineer"] == MIGRATED["engineer"] and links["workspace_admin"] == SEEDED["workspace_admin"]


@requires_postgres
def test_two_processes_that_start_together_upgrade_once(postgres: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        await asyncio.gather(start_platform(factory), start_platform(factory))
        return await role_links(factory), await recorded_upgrades(factory)

    links, upgrades = run_scenario(postgres, scenario)
    assert links == SEEDED
    assert upgrades == [("Developer", None), ("Workspace admin", None)]


@requires_postgres
def test_a_start_waits_for_an_open_admin_edit_and_respects_it(postgres: ScratchDatabase) -> None:
    kept = {"read", "work_items"}

    async def scenario(factory: Factory):
        await as_before_the_upgrade(factory)
        async with factory() as db:
            await edit_engineer(db, {"function_keys": sorted(kept)})
            async with running(start_platform(factory)) as starting:
                await wait_blocked_by(factory, await backend_pid(db), starting)
                await db.commit()
                await starting
        return await role_links(factory)

    links = run_scenario(postgres, scenario)
    assert links["engineer"] == kept and links["workspace_admin"] == SEEDED["workspace_admin"]


@requires_postgres
def test_an_admin_edit_from_before_the_upgrade_gets_a_version_conflict(postgres: ScratchDatabase) -> None:
    async def edit(factory: Factory) -> str:
        async with factory() as db:
            try:
                await edit_engineer(db, {"function_keys": ["read"]})
            except WorkRoleError as error:
                return error.code
            await db.commit()
        return "saved"

    async def scenario(factory: Factory):
        await as_before_the_upgrade(factory)
        async with factory() as db, platform_maintenance("test: an upgrade that has not committed yet"):
            await upgrade_seed_catalog(db)
            async with running(edit(factory)) as editing:
                await wait_blocked_by(factory, await backend_pid(db), editing)
                await db.commit()
                answer = await editing
        return answer, await role_links(factory)

    assert run_scenario(postgres, scenario) == ("version_conflict", SEEDED)
