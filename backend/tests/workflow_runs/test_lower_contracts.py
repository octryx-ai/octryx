"""The contracts below workflow runs depend on the models only, and the owner keeps offering the same objects."""

from __future__ import annotations

import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest

from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

BACKEND = Path(__file__).resolve().parents[2]
CONTRACTS = "app.services.workflow_run_contracts"
HUMANS = "app.services.workspace_humans"
OWNER = "app.services.workflow_runs"
MODULES = (f"{CONTRACTS}.lifecycle", f"{CONTRACTS}.phase_marker", f"{CONTRACTS}.published_flows",
           f"{CONTRACTS}.session_runs", f"{CONTRACTS}.spec_approval", f"{CONTRACTS}.start_trigger",
           f"{CONTRACTS}.triage_routes", HUMANS)
OFFERED = (
    ("states", "lifecycle", ("ACTIVE_STATUSES", "KIND_PHASED", "ROLE_MAIN", "RUNTIME_CHAT", "STATUS_COMPLETED",
                             "STATUS_FAILED", "STATUS_PAUSED", "STATUS_RUNNING", "STATUS_STOPPED", "STATUS_WAITING",
                             "TERMINAL_STATUSES")),
    ("phase_marker", "phase_marker", ("RUN_PHASE_CONTRACT_KEY", "is_run_phase_contract")),
    ("engine", "published_flows", ("published_phased_flow",)),
    ("records", "session_runs", ("active_run_for_session", "latest_run_for_session", "main_session_id")),
    ("product_owner_wait", "spec_approval", ("RULE_PRODUCT_OWNER", "SPEC_APPROVAL_CONFIG_KEY",
                                             "normalize_spec_approval")),
    ("start_trigger", "start_trigger", ("STARTED_BY", "STARTED_BY_PULL_REQUEST", "STARTED_BY_WORK_ITEM",
                                        "started_by")),
    ("definition_of_ready", "triage_routes", ("TRIAGE_WORKFLOW_KEY",)),
    ("triage_routing", "triage_routes", ("CONFIG_KEY", "RoutingSettingsError", "normalize_config_value",
                                         "normalize_routes", "normalize_settings")),
)


def _module(path: str) -> str:
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def test_the_contracts_reach_no_other_service():
    wanted = {CONTRACTS, HUMANS, "app.models", OWNER, "app.services.work_role_model", "app.services.attention"}
    sources = {path: text for path, text in app_sources().items() if package_of(_module(path)) in wanted}
    graph, private = python_edges(index_sources(sources))
    assert (graph[CONTRACTS], graph[HUMANS]) == ({"app.models"}, {"app.models"})
    assert {CONTRACTS, HUMANS} <= graph[OWNER]
    assert not [item for item in private if CONTRACTS in item or HUMANS in item]


def test_the_contracts_load_without_the_workflow_runs_package():
    code = (f"import sys, {', '.join(MODULES)}\n"
            f"print([m for m in sys.modules if m == '{OWNER}' or m.startswith('{OWNER}.')])")
    result = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "[]"


@pytest.mark.parametrize(("owner", "contract", "names"), OFFERED)
def test_the_owner_still_offers_the_same_objects(owner, contract, names):
    upper, lower = import_module(f"{OWNER}.{owner}"), import_module(f"{CONTRACTS}.{contract}")
    assert [name for name in names if getattr(upper, name) is not getattr(lower, name)] == []


def test_work_roles_still_offers_the_workspace_humans():
    upper, lower = import_module(f"{OWNER}.work_roles"), import_module(HUMANS)
    assert (upper.active_human, upper.workspace_humans) == (lower.active_human, lower.workspace_humans)
