"""The session contracts load without the session engine, and the session modules publish the same objects."""

from __future__ import annotations

import importlib
import subprocess
import sys

import pytest

from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources

PACKAGE = "app.services.session_contracts"

# session module with behaviour of its own -> contract module -> the names both must share
SHARED_NAMES = {
    ("run_state", "run_state"): (
        "RUN_STATUS_IN_PROGRESS", "RUN_STATUS_AWAITING_APPROVAL", "RUN_STATUS_AWAITING_SUBAGENTS",
        "RUN_STATUS_COMPLETED", "RUN_STATUS_FAILED", "RUN_STATUS_STOPPED", "RUN_STATUS_METADATA_KEY",
        "RUN_COMPLETION_REASON_METADATA_KEY", "get_session_run_status", "get_session_run_completion_reason"),
    ("stream", "live_stream"): ("SessionStreamManager", "session_stream_manager"),
    ("collaboration", "access"): (
        "get_session_access_role", "list_accessible_sessions", "require_session_access"),
    ("turn_preparation", "thinking_levels"): ("VALID_THINKING_LEVELS", "resolve_thinking_level"),
    ("children.slots", "child_tasks"): (
        "child_resume_mode", "child_task", "children_of", "set_task", "task_state"),
    ("workspace_storage", "workspace_objects"): (
        "SessionWorkspaceStorageConfig", "normalize_workspace_storage_backend", "normalize_workspace_storage_prefix",
        "session_workspace_object_prefix", "workspace_current_object_key"),
    ("workspace_sync", "workspace_sync_policy"): (
        "DEFAULT_SYNC_EXCLUDED_DIRS", "DEFAULT_SYNC_EXCLUDED_GLOBS", "DEFAULT_SYNC_MAX_FILE_COUNT",
        "WorkspaceSyncPolicy"),
}


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


def _contracts(index: ModuleIndex) -> list[str]:
    return sorted(module for module in index.app_modules if module.startswith(f"{PACKAGE}."))


def test_no_contract_reaches_the_session_engine_or_another_cyclic_service(index):
    pending = [PACKAGE, *_contracts(index)]
    assert len(pending) > 1
    seen: set[str] = set()
    while pending:
        module = pending.pop()
        if module not in seen:
            seen.add(module)
            pending.extend(import_edges(index, module, module_level_only=False))

    reached_services = {package_of(module) for module in seen if module.startswith("app.services.")}
    assert reached_services == {PACKAGE}


def test_a_fresh_process_loads_every_contract_without_the_session_engine(index):
    modules = _contracts(index)
    assert {f"{PACKAGE}.{contract}" for _module, contract in SHARED_NAMES} < set(modules)
    script = (
        "import importlib, sys\n"
        f"for name in {modules!r}:\n"
        "    importlib.import_module(name)\n"
        "print(sorted(m for m in sys.modules if m == 'app.services.session' or m.startswith('app.services.session.')))\n"
    )
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120, check=False)

    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().splitlines()[-1] == "[]"


@pytest.mark.parametrize(("module", "contract"), sorted(SHARED_NAMES))
def test_a_session_module_publishes_the_contract_objects(module, contract):
    package = "session_workspace" if module.startswith("workspace_") else "session"
    public = importlib.import_module(f"app.services.{package}.{module}")
    owner = importlib.import_module(f"{PACKAGE}.{contract}")
    for name in SHARED_NAMES[(module, contract)]:
        assert getattr(public, name) is getattr(owner, name), name
