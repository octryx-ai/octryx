"""The policy packages read a shared contract from its owner, and the values in force stay the same."""

from __future__ import annotations

import pytest

from app.services.classification_tool_policy import classification_tool_policy_section
from app.services.governed_default_tool_sets import GOVERNED_DEFAULT_TOOL_SETS, governed_default_tool_set
from app.services.model_gateway.data_policy.classification import resolve_data_classification
from app.services.policy_lists.live import live_policy_lists, refresh_live_policy_lists, reset_live_policy_lists
from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

SERVICES = "app.services."
REMOVED = (
    ("governed_default_tool_sets", "policy_lists"),
    ("skill_catalog", "policy_engine"),
    ("classification_tool_policy", "model_gateway"),
    ("policy_engine", "classification_tool_policy"),
)
# The modules that build a Cedar question or render policies: a decision never loads the gateway that asks it.
QUESTION_MODULES = (
    "policy_engine.builder", "policy_evaluation.classified", "devices.device_point", "agent_gateway.gateway_point",
    "policy_engine.points", "policy_engine.translator", "policy_evaluation.tool_admission",
    "policy_evaluation.remote_admission", "agent_gateway.seat_admission", "agent_gateway.cedar_rules",
)


@pytest.fixture(scope="module")
def index():
    return index_sources(app_sources())


@pytest.fixture(scope="module")
def graph(index) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for module in index.app_modules:
        targets = {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
        found.setdefault(package_of(module), set()).update(targets - {package_of(module)})
    return found


@pytest.mark.parametrize(("source", "target"), REMOVED)
def test_the_package_no_longer_imports_the_other_owner(graph, source, target):
    assert SERVICES + target in graph
    assert SERVICES + target not in graph[SERVICES + source]


def test_the_new_owners_are_in_no_package_cycle(graph):
    owners = {SERVICES + "governed_default_tool_sets", SERVICES + "governance", SERVICES + "policy_evaluation"}
    assert owners <= set(graph)
    assert [owners & set(found) for found in cycles(graph) if owners & set(found)] == []


@pytest.mark.parametrize("name", QUESTION_MODULES)
def test_a_question_module_loads_no_model_gateway(index, name):
    edges = import_edges(index, SERVICES + name, module_level_only=False)
    assert not [edge for edge in edges if edge.startswith(SERVICES + "model_gateway")]


@pytest.mark.asyncio
async def test_a_refresh_publishes_the_stored_sets_and_a_reset_the_seed(db):
    live = await refresh_live_policy_lists(db)
    assert governed_default_tool_set(" Diagnosis ") is live.default_tool_sets["diagnosis"]
    reset_live_policy_lists()
    assert governed_default_tool_set("diagnosis") is GOVERNED_DEFAULT_TOOL_SETS["diagnosis"]
    assert dict(live_policy_lists().default_tool_sets) == GOVERNED_DEFAULT_TOOL_SETS


@pytest.mark.asyncio
@pytest.mark.parametrize("data_policy", [
    None, {}, "internal", {"classification": None}, {"classification": "no-such-level"},
    {"classification": " Confidential "}, {"classification": "secret"},
])
async def test_the_tool_section_names_the_level_the_gateway_resolves(db, data_policy):
    config = {"data_policy": data_policy}
    section = await classification_tool_policy_section(db, config, project_id="ws-1")
    resolved = resolve_data_classification(project_data_policy=data_policy)
    assert section["level"] == (resolved.classification if resolved.resolved else None)
    assert ("connectors" in section) is resolved.resolved
