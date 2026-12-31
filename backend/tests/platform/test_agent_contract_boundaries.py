"""The agent contracts load without any service, and the provider clients never depend on the runtime chain."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources
from tests.guards._support import BACKEND

CONTRACTS = "app.agent.contracts"
PROVIDERS = "app.agent.providers"
RUNTIME = "app.agent.runtime"
CONTRACT_MODULES = (
    "error_classification",
    "fallback_policy",
    "limits",
    "provider_drivers",
    "runtime_admission",
    "runtime_errors",
    "sampling",
)


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


def _targets(index: ModuleIndex, package: str) -> set[str]:
    modules = [module for module in index.app_modules if package_of(module) == package]
    assert modules, f"no module in {package}"
    edges = {edge for module in modules for edge in import_edges(index, module, module_level_only=False)}
    return {package_of(edge) for edge in edges} - {package}


def test_providers_and_runtime_do_not_import_each_other_in_a_loop(index):
    assert RUNTIME not in _targets(index, PROVIDERS)
    assert PROVIDERS in _targets(index, RUNTIME)


def test_the_contracts_depend_only_on_the_shared_limits(index):
    assert _targets(index, CONTRACTS) <= {"app.runtime_limits"}
    assert _targets(index, "app.runtime_limits") == set()


def test_both_packages_read_the_contracts_from_their_owner(index):
    removed = {f"{RUNTIME}.{name}" for name in ("engine_limits", "runtime_admission_contract", "runtime_errors",
                                               "runtime_fallback_policy")}
    assert (removed | {f"{PROVIDERS}.sampling_capabilities"}).isdisjoint(index.app_modules)
    # The registry stays public for other packages; the providers and the runtime read the contract itself.
    registry = f"{PROVIDERS}.provider_registry"
    assert registry in index.app_modules
    modules = [module for module in index.app_modules if package_of(module) in {PROVIDERS, RUNTIME}]
    detours = {module for module in modules if registry in import_edges(index, module, module_level_only=False)}
    assert detours == set()


def test_the_fresh_process_check_covers_every_contract(index):
    assert {f"{CONTRACTS}.{name}" for name in CONTRACT_MODULES} == {
        module for module in index.app_modules if module.startswith(f"{CONTRACTS}.")}


@pytest.mark.parametrize("name", CONTRACT_MODULES)
def test_a_contract_loads_in_a_fresh_process_without_the_platform(name):
    script = (f"import json, sys\nimport {CONTRACTS}.{name}\n"
              "print(json.dumps(sorted(m for m in sys.modules if m.split('.')[0] == 'app')))")
    run = subprocess.run([sys.executable, "-c", script], cwd=BACKEND, capture_output=True, text=True, check=True)
    loaded = set(json.loads(run.stdout.splitlines()[-1]))
    allowed = {"app", "app.agent", "app.runtime_limits", CONTRACTS}
    assert {module for module in loaded if not module.startswith(f"{CONTRACTS}.")} <= allowed
