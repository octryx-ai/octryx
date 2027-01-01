"""Seeding and the phased editor belong to ``flow_definitions``; the seed marker and digest depend on neither side."""

from __future__ import annotations

import pytest

from app.services.flow_seed_contract import SEED_MARKER, definition_digest
from tests.guards._import_cycles import cycles, import_edges, import_time_cycles, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

CONTRACT = "app.services.flow_seed_contract"
OWNER, RUNS = "app.services.flow_definitions", "app.services.workflow_runs"
MOVED = (f"{OWNER}.seeding", f"{OWNER}.phased_editor")


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


@pytest.fixture(scope="module")
def package_graph(index) -> dict[str, set[str]]:
    return python_edges(index)[0]


def test_no_run_module_imports_the_definition_owner(index):
    found = {module: sorted(edge for edge in import_edges(index, module, module_level_only=False)
                            if package_of(edge) == OWNER)
             for module in index.app_modules if package_of(module) == RUNS}
    assert {module: edges for module, edges in found.items() if edges} == {}


def test_the_seed_contract_imports_nothing_of_the_app(index):
    assert set(import_edges(index, CONTRACT, module_level_only=False)) - {"app", "app.services"} == set()


def test_the_move_adds_no_package_cycle_edge(package_graph):
    known = set(BASELINE.read_text(encoding="utf-8").splitlines())
    new = {f"python {edge}" for edge in graph_debt(package_graph)} - known
    assert sorted(edge for edge in new if {OWNER, RUNS, CONTRACT} & set(edge.split())) == []
    assert [found for found in cycles(package_graph) if CONTRACT in found] == []


def test_the_moved_modules_are_in_no_load_cycle(index):
    assert set(MOVED) <= set(index.app_modules)
    assert [found for found in import_time_cycles(index) if set(MOVED) & set(found)] == []


def test_the_stored_digest_format_is_unchanged():
    # Installed versions carry these values: another marker or digest would make every shipped workflow admin-owned.
    assert SEED_MARKER == "phased_workflows"
    assert definition_digest({"b": 1, "a": "ä"}) == definition_digest({"a": "ä", "b": 1})
    assert definition_digest({}) == "sha256:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
