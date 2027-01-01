"""Concurrent deliveries and secret rotation against a disposable PostgreSQL database migrated to head."""

from __future__ import annotations

import asyncio

import pytest

from app.models import PluginInstall
from app.services.plugins.events_secret import issue_secret
from tests.knowledge_retention_postgres_support import requires_postgres
from tests.plugin_events_postgres_support import Hold, plugin_workspace

pytestmark = [requires_postgres, pytest.mark.asyncio]

RETRIES = 4
DUPLICATE = {"event_id": None, "duplicate": True}


def _refused(answer) -> bool:
    return (answer.status_code, answer.json()["detail"]["code"]) == (401, "signature_invalid")


async def test_deliveries_of_one_event_wait_for_the_first_and_count_once():
    async with plugin_workspace() as plugin, asyncio.TaskGroup() as tasks:
        secret, hold = await plugin.new_secret(), Hold()
        first = tasks.create_task(plugin.push(secret, "msg-1", hold=hold))
        await hold.reached_by(first)
        retries = [tasks.create_task(plugin.push(secret, "msg-1")) for _ in range(RETRIES)]
        await plugin.wait_blocked(hold, retries)

        # Only the same event waits: another one is taken while the first is still uncommitted.
        other = await plugin.push(secret, "msg-2")
        assert (other.status_code, other.json()["duplicate"]) == (202, False)
        assert await plugin.stored() == [(other.json()["event_id"], "msg-2")]

        hold.release()
        accepted = await first
        assert (accepted.status_code, accepted.json()["duplicate"]) == (202, False)
        for retry in retries:
            answer = await retry
            assert (answer.status_code, answer.json()) == (202, DUPLICATE)
        assert await plugin.stored() == [(accepted.json()["event_id"], "msg-1"), (other.json()["event_id"], "msg-2")]


async def test_a_delivery_lost_before_its_commit_leaves_the_event_to_exactly_one_waiting_retry():
    async with plugin_workspace() as plugin, asyncio.TaskGroup() as tasks:
        secret, hold = await plugin.new_secret(), Hold(fail=True)
        lost = tasks.create_task(plugin.push(secret, "msg-1", hold=hold))
        await hold.reached_by(lost)
        retries = [tasks.create_task(plugin.push(secret, "msg-1")) for _ in range(RETRIES)]
        await plugin.wait_blocked(hold, retries)

        hold.release()
        assert (await lost).status_code == 500
        answers = [await retry for retry in retries]
        assert [answer.status_code for answer in answers] == [202] * RETRIES
        taken = [answer.json()["event_id"] for answer in answers if not answer.json()["duplicate"]]
        assert len(taken) == 1
        assert await plugin.stored() == [(taken[0], "msg-1")]


async def test_a_rotation_committed_after_the_signature_check_refuses_the_delivery():
    async with plugin_workspace() as plugin, asyncio.TaskGroup() as tasks:
        old, hold = await plugin.new_secret(), Hold()
        rotation = tasks.create_task(plugin.rotate(hold=hold))
        await hold.reached_by(rotation)
        # The new secret is uncommitted, so the old signature passes; the delivery then waits on the install's row.
        delivery = tasks.create_task(plugin.push(old, "msg-1"))
        await plugin.wait_blocked(hold, [delivery])

        hold.release()
        issued = await rotation
        assert issued.status_code == 201
        assert _refused(await delivery)
        assert await plugin.stored() == []
        # The sender's retry under the new secret is a first delivery, not a duplicate.
        again = await plugin.push(issued.json()["event_secret"], "msg-1")
        assert (again.status_code, again.json()["duplicate"]) == (202, False)


async def test_a_secret_replaced_without_the_install_lock_still_refuses_the_delivery():
    async with plugin_workspace() as plugin, asyncio.TaskGroup() as tasks:
        old, hold = await plugin.new_secret(), Hold()

        async def replace() -> None:
            # Only the secret's row is locked here: the delivery must notice through that row alone.
            async with plugin.session() as session:
                await issue_secret(session, await session.get(PluginInstall, plugin.install_id))
                await hold.pause(session)
                await session.commit()

        replacement = tasks.create_task(replace())
        await hold.reached_by(replacement)
        delivery = tasks.create_task(plugin.push(old, "msg-1"))
        await plugin.wait_blocked(hold, [delivery])

        hold.release()
        await replacement
        assert _refused(await delivery)
        assert await plugin.stored() == []


async def test_a_rotation_waits_for_a_checked_delivery_and_then_ends_the_old_secret():
    async with plugin_workspace() as plugin, asyncio.TaskGroup() as tasks:
        old, hold = await plugin.new_secret(), Hold()
        delivery = tasks.create_task(plugin.push(old, "msg-1", hold=hold))
        await hold.reached_by(delivery)
        rotation = tasks.create_task(plugin.rotate())
        await plugin.wait_blocked(hold, [rotation])

        hold.release()
        accepted, issued = await delivery, await rotation
        assert (accepted.status_code, accepted.json()["duplicate"], issued.status_code) == (202, False, 201)
        assert _refused(await plugin.push(old, "msg-2"))
        retried = await plugin.push(issued.json()["event_secret"], "msg-1")
        assert (retried.status_code, retried.json()) == (202, DUPLICATE)
        assert await plugin.stored() == [(accepted.json()["event_id"], "msg-1")]
