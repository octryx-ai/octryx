"""The account recovery notices have one owner below admin and the tools, and never block the recovery."""

from __future__ import annotations

import subprocess
import sys

import pytest

from app.services import account_recovery_notice as notices
from app.services.admin.governance import account_recovery_notice as admin_path
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

ADMIN = "app.services.admin"
NOTICE = "app.services.account_recovery_notice"
TOOLS = "app.tools"


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    return python_edges(index_sources(app_sources()))[0]


def _reached(graph: dict[str, set[str]], start: str) -> set[str]:
    seen: set[str] = set()
    waiting = [start]
    while waiting:
        new = graph.get(waiting.pop(), set()) - seen
        seen |= new
        waiting += new
    return seen


def test_the_tools_use_the_notice_owner_and_not_admin(graph):
    assert NOTICE in graph[TOOLS] and ADMIN not in graph[TOOLS]
    assert NOTICE in graph[ADMIN]


def test_no_import_cycle_holds_the_notices(graph):
    assert package_of(NOTICE) == NOTICE
    assert not _reached(graph, NOTICE) & {NOTICE, ADMIN, TOOLS}


@pytest.mark.parametrize("module", [NOTICE, "app.services.admin.governance.account_recovery_notice",
                                    "app.tools.admin_impl._admin_user_accounts"])
def test_each_module_loads_first_in_a_fresh_process(module):
    done = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, text=True, timeout=120,
                          check=False)
    assert done.returncode == 0, done.stderr


def test_the_admin_import_path_gives_the_same_functions():
    assert admin_path.notify_email_changed is notices.notify_email_changed
    assert admin_path.notify_password_reset is notices.notify_password_reset


@pytest.mark.asyncio
@pytest.mark.parametrize(("notify", "title"), [
    (notices.notify_email_changed, "Your email address was changed by an administrator"),
    (notices.notify_password_reset, "Your password was reset by an administrator"),
])
async def test_each_notice_goes_to_the_person(monkeypatch, notify, title):
    sent = []

    async def create(db, **values):
        sent.append((db, values))

    monkeypatch.setattr(notices, "create_notification", create)
    session = object()
    await notify(session, "user-1")
    assert sent == [(session, {"user_id": "user-1", "notification_type": "account_recovery", "title": title,
                               "body": "If you did not ask for this, contact your security team."})]


@pytest.mark.asyncio
async def test_a_failed_notice_is_logged_and_does_not_block_the_recovery(monkeypatch, caplog):
    async def create(_db, **_values):
        raise RuntimeError("outbox down")

    monkeypatch.setattr(notices, "create_notification", create)
    await notices.notify_password_reset(object(), "user-1")
    assert "account recovery notice failed" in caplog.text
