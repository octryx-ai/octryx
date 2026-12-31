"""The execution runtime reads its own stored settings and resolves them exactly like the full platform settings."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import tests.support.isolated_environment  # noqa: F401, I001 - before any app import
from app.db import Base
from app.models import SystemConfig
from app.services.execution_runtime.config import resolve_execution_runtime_config, runtime_config_from_settings
from app.services.execution_runtime.stored_settings import STORED_SETTING_KEYS, load_stored_runtime_settings
from app.services.system_config import constants, get_agent_runtime_settings

PREFIX = "execution_runtime_"
PROVIDER = PREFIX + "provider"
NETWORK = PREFIX + "docker_network_mode"
FALLBACK = PREFIX + "allow_host_fallback"
SANDBOX = PREFIX + "sandbox_mode"
IMAGE = PREFIX + "docker_image"
MEMORY = PREFIX + "docker_memory_mb"
PIDS = PREFIX + "docker_pids_limit"


@pytest_asyncio.fixture
async def db():
    # An empty database: the shared one is seeded, and only the stored rows matter here.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine) as session:
        yield session
    await engine.dispose()


async def _store(db, values: dict[str, str]) -> None:
    db.add_all([SystemConfig(key=f"agent.{name}", value=value) for name, value in values.items()])
    await db.flush()


def test_the_stored_keys_are_the_ones_the_settings_page_writes():
    written = {value for name, value in vars(constants).items()
               if name.startswith("AGENT_EXECUTION_RUNTIME_") and name.endswith("_KEY")}
    assert set(STORED_SETTING_KEYS.values()) == written


async def test_absent_rows_are_absent_and_an_empty_row_stays_visible(db):
    assert await load_stored_runtime_settings(db) == {}
    await _store(db, {PROVIDER: "  "})
    assert await load_stored_runtime_settings(db) == {PROVIDER: ""}


@pytest.mark.parametrize("stored", [
    {},
    {PROVIDER: " Docker ", IMAGE: " python:3.13 ", NETWORK: "BRIDGE", FALLBACK: "Yes"},
    {FALLBACK: "nonsense", SANDBOX: "compat"},
    {SANDBOX: " HARD ", FALLBACK: "true"},
    {MEMORY: "0", PIDS: "1"},
    {MEMORY: "999999", PIDS: "999999"},
    {MEMORY: "many", PIDS: " "},
    {IMAGE: "  "},
])
@pytest.mark.parametrize("project", [
    {},
    {SANDBOX: "compat"},
    {PROVIDER: "host", FALLBACK: True, MEMORY: 256},
])
async def test_the_result_equals_the_one_from_the_full_platform_settings(db, stored, project):
    await _store(db, stored)
    expected = runtime_config_from_settings(project, await get_agent_runtime_settings(db))
    assert await resolve_execution_runtime_config(db, project_config=project) == expected


async def test_a_hard_platform_sandbox_keeps_host_fallback_off_under_a_compat_project(db):
    await _store(db, {SANDBOX: "hard", FALLBACK: "true"})
    config = await resolve_execution_runtime_config(db, project_config={SANDBOX: "compat"})
    assert (config.sandbox_mode, config.allow_host_fallback) == ("compat", False)
