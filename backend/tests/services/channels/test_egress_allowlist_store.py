"""The stored private-host allowlist: one ``system_configs`` row, which the general config API reads the same way."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import SystemConfig
from app.services.outbound_egress.allowlist_store import read_stored_allowlist, write_stored_allowlist
from app.services.outbound_egress.private_hosts import (
    PRIVATE_HOST_ALLOWLIST_KEY,
    PrivateHostAllowlistError,
    private_host_policy_keys,
    read_private_host_allowlist,
    replace_private_host_entries,
)
from app.services.system_config import get_system_config_value, set_system_config_value


async def _row(db) -> SystemConfig | None:
    query = select(SystemConfig).where(SystemConfig.key == PRIVATE_HOST_ALLOWLIST_KEY)
    return (await db.execute(query)).scalar_one_or_none()


@pytest.mark.asyncio
async def test_a_value_is_created_updated_and_removed(db):
    assert await read_stored_allowlist(db) is None
    await write_stored_allowlist(db, '{"jira": ["10.0.0.5:443"]}')
    created = await _row(db)
    assert created.description == "Admin-governed private host:port allowlist per on-prem connection type."

    await write_stored_allowlist(db, '{"jira": ["10.0.0.6:443"]}')
    assert (await _row(db)).value == '{"jira": ["10.0.0.6:443"]}'

    await write_stored_allowlist(db, None)
    assert await _row(db) is None
    await write_stored_allowlist(db, None)
    assert await read_stored_allowlist(db) is None


@pytest.mark.asyncio
async def test_the_general_config_api_and_the_store_share_the_row(db):
    await replace_private_host_entries(db, connection="jira", entries=["10.0.0.5:443"], actor_user_id="")
    assert await get_system_config_value(db, PRIVATE_HOST_ALLOWLIST_KEY) == await read_stored_allowlist(db)

    await set_system_config_value(db, key=PRIVATE_HOST_ALLOWLIST_KEY, value='{"gitlab": ["10.0.0.7:8443"]}')
    assert await private_host_policy_keys(db, "gitlab") == {"10.0.0.7:8443"}
    assert (await read_private_host_allowlist(db))["jira"] == []


@pytest.mark.asyncio
async def test_a_blank_row_is_an_empty_allowlist(db):
    db.add(SystemConfig(key=PRIVATE_HOST_ALLOWLIST_KEY, value=" "))
    await db.flush()

    assert await read_stored_allowlist(db) is None
    assert await private_host_policy_keys(db, "jira") == frozenset()


@pytest.mark.asyncio
async def test_clearing_the_last_entry_removes_the_row(db):
    await replace_private_host_entries(db, connection="jira", entries=["10.0.0.5:443"], actor_user_id="")
    assert await replace_private_host_entries(db, connection="jira", entries=[], actor_user_id="") == []
    assert await _row(db) is None


@pytest.mark.asyncio
async def test_a_corrupt_row_fails_closed_until_an_admin_replaces_it(db):
    db.add(SystemConfig(key=PRIVATE_HOST_ALLOWLIST_KEY, value="not json"))
    await db.flush()
    with pytest.raises(PrivateHostAllowlistError) as refused:
        await private_host_policy_keys(db, "jira")
    assert refused.value.reason == "private_host_allowlist_unavailable"

    await replace_private_host_entries(db, connection="jira", entries=["10.0.0.5:443"], actor_user_id="")
    assert await private_host_policy_keys(db, "jira") == {"10.0.0.5:443"}
