"""The start card's Jira read runs outside any write transaction: other connections can write while it waits."""

from __future__ import annotations

import sqlite3

import pytest

from app.services.workflow_routing import phased_start_jira
from tests.chat_phased_workflow_start_support import _record, _send, _workspace, fakes  # noqa: F401
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.support.isolated_environment import TEST_DATABASE_PATH

pytestmark = [pytest.mark.workflow_proposals, pytest.mark.usefixtures("scripted_pool")]


def _writer_lock_error() -> str | None:
    probe = sqlite3.connect(TEST_DATABASE_PATH, timeout=0.2, isolation_level=None)
    try:
        probe.execute("BEGIN IMMEDIATE")
        probe.execute("ROLLBACK")
    except sqlite3.OperationalError as error:
        return str(error)
    finally:
        probe.close()
    return None


@pytest.mark.asyncio
@pytest.mark.committed_db  # the lock only exists between independent sessions
async def test_the_jira_read_of_a_start_card_holds_no_write_lock(client, db, auth_headers, fakes, monkeypatch):  # noqa: F811
    fakes("epic-delivery")
    seen: list[str | None] = []

    async def read(_db, *, session, key):
        # A policy flush or any other request writes on its own connection while Jira answers.
        seen.append(_writer_lock_error())
        return {"key": key, "title": "Pantry management", "description": "", "issue_type": "Epic"}

    monkeypatch.setattr(phased_start_jira, "read_jira_issue", read)
    session_id = await _send(client, auth_headers, project_id=await _workspace(db),
                             prompt="Implement the existing epic CHEF-12")

    assert seen == [None], "the turn kept its write transaction open across the Jira read"
    assert (await _record(db, session_id))["start"]["work_item"]["key"] == "CHEF-12"
