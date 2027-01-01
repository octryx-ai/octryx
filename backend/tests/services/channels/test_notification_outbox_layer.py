"""The notification outbox stays below the services that notify: it reaches none of them, and no cycle holds it."""

from __future__ import annotations

import subprocess
import sys

import pytest

from app import fence_marks
from app.services import notification_delivery, notification_outbox, team_notification
from app.services.content_fencing import knowledge as knowledge_fence
from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources

OUTBOX = "app.services.notification_outbox"
SECRET = "app.services.secret"
TEAM = "app.services.team_notification"
DELIVERY = "app.services.notification_delivery"


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


def _imported_packages(index: ModuleIndex, package: str) -> set[str]:
    modules = [module for module in index.app_modules if package_of(module) == package]
    assert modules, package
    edges = {edge for module in modules for edge in import_edges(index, module, module_level_only=False)}
    return {package_of(edge) for edge in edges} - {package}


def _reached(index: ModuleIndex, start: str) -> set[str]:
    seen: set[str] = set()
    waiting = [start]
    while waiting:
        new = _imported_packages(index, waiting.pop()) - seen
        seen |= new
        waiting += new
    return seen


def test_the_outbox_imports_only_database_and_leaf_modules(index):
    assert _imported_packages(index, OUTBOX) == {"app.db", "app.models", "app.fence_marks",
                                                 "app.services.error_facts"}


def test_secret_reaches_the_outbox_and_neither_team_notification_nor_delivery(index):
    reached = _reached(index, SECRET)
    assert OUTBOX in reached and not reached & {TEAM, DELIVERY}
    assert DELIVERY not in _imported_packages(index, TEAM)


def test_no_import_cycle_holds_the_outbox_or_secret(index):
    assert OUTBOX not in _reached(index, OUTBOX)
    assert SECRET not in _reached(index, SECRET)


@pytest.mark.parametrize("module", [OUTBOX, SECRET, TEAM, DELIVERY, "app.services.content_fencing.knowledge"])
def test_each_package_loads_first_in_a_fresh_process(module):
    done = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, text=True, timeout=120,
                          check=False)
    assert done.returncode == 0, done.stderr


def test_the_previous_import_paths_give_the_same_objects():
    assert team_notification.create_notification is notification_outbox.create_notification
    assert knowledge_fence.unfence_text is fence_marks.unfence_text
    assert knowledge_fence.NOTICE_FIELD == fence_marks.NOTICE_FIELD
    for name in ("TEMPLATE_ENV", "enqueue_outbound_notification_deliveries",
                 "enqueue_project_notification_deliveries"):
        assert getattr(notification_delivery, name) is getattr(notification_outbox, name)
    assert all(hasattr(notification_delivery, name) for name in notification_delivery.__all__)
