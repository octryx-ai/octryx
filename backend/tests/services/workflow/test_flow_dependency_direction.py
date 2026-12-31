"""The flow packages import their rules from the owner, directly: no back edge, no new cycle, nothing bound at import."""

from __future__ import annotations

import ast

import pytest

from app.services import flow_definitions, flow_draft_service, flow_post_channels, flow_publish_review, flow_tasks
from app.services.channel_config import service as channel_service
from app.services.flow_access import dispatch_guard
from app.services.flows import post_targets, views
from app.services.workflow_runs import self_publish as self_publish_rule
from app.services.workflow_runs import version_four_eyes
from app.services.workflow_runs.sources import post_targets as post_rule
from tests.guards._import_cycles import cycles, import_edges, import_time_cycles, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

REMOVED = (
    ("flow_definitions", "flow_draft_service"),
    ("flow_definitions", "flow_publish_review"),
    ("flow_definitions", "flows"),
    ("flow_draft_service", "workflow_runs"),
    ("channel_config", "flows"),
    ("flows", "flow_publish_review"),
    ("workflow_runs", "flow_draft_service"),
    ("workflow_runs", "flow_publish_review"),
    ("workflow_runs", "flows"),
)
OWN = tuple(f"app.services.{name}" for name in (
    "channel_config", "flow_budget", "flow_definitions", "flow_draft_service", "flow_post_channels",
    "flow_publish_review", "flow_tasks", "flows", "workflow_run_contracts", "workflow_runs"))


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


@pytest.fixture(scope="module")
def package_graph(index) -> dict[str, set[str]]:
    return python_edges(index)[0]


@pytest.mark.parametrize(("source", "target"), REMOVED)
def test_the_back_edge_is_gone(package_graph, source, target):
    assert f"app.services.{target}" not in package_graph[f"app.services.{source}"]


@pytest.mark.parametrize("package", [
    "channel_config", "flow_budget", "flow_draft_service", "flow_post_channels", "flow_publish_review", "flow_tasks",
    "workflow_run_contracts"])
def test_the_package_is_in_no_import_cycle(package_graph, package):
    name = f"app.services.{package}"
    assert name in package_graph
    assert [len(found) for found in cycles(package_graph) if name in found] == []


def test_no_flow_package_gains_a_cycle_edge(package_graph):
    known = set(BASELINE.read_text(encoding="utf-8").splitlines())
    found = {f"python {edge}" for edge in graph_debt(package_graph)}
    assert sorted(edge for edge in found - known if set(edge.split()) & set(OWN)) == []


def test_no_run_module_reaches_flows(index):
    found = {(module, edge) for module in index.app_modules if package_of(module) == "app.services.workflow_runs"
             for edge in import_edges(index, module, module_level_only=False)
             if package_of(edge) == "app.services.flows"}
    assert found == set()


def test_no_flow_module_joins_a_load_cycle(index):
    scoped = ("app.services.flow", "app.services.channel_config", "app.services.workflow_runs.self_publish",
              "app.services.workflow_runs.version_four_eyes", "app.services.workflow_runs.sources",
              "app.services.workflow_runs.run_events", "app.services.workflow_run_contracts")
    assert [found for found in import_time_cycles(index) if any(name.startswith(scoped) for name in found)] == []


def test_no_flow_module_rebinds_a_global(index):
    scoped = ("app.services.flow_", "app.services.flows", "app.services.channel_config")
    assert [module for module in index.app_modules if module.startswith(scoped)
            and any(isinstance(node, ast.Global) for node in ast.walk(index.trees[module]))] == []


def test_the_earlier_names_are_the_owners_functions():
    assert flow_draft_service.save_flow_draft is flow_definitions.save_flow_draft
    assert flow_publish_review.request_review is flow_definitions.request_review
    for name in ("author_may_self_publish", "is_shipped_seed", "needs_four_eyes", "publish_permission",
                 "require_publish_four_eyes"):
        assert getattr(flow_publish_review, name) is getattr(version_four_eyes, name)
    for name in ("definition_post_errors", "own_post_targets", "post_nodes", "post_target_refusal"):
        assert getattr(post_targets, name) is getattr(post_rule, name)
    assert self_publish_rule.self_publishable({}) is False
    assert channel_service.release_channel is flow_post_channels.release_channel is post_targets.release_channel
    assert dispatch_guard.is_flow is flow_tasks.is_flow
    assert dispatch_guard.is_flow_workflow is flow_tasks.is_flow_workflow
    assert views.flow_key is flow_tasks.flow_key


@pytest.mark.parametrize(("definition", "allowed"), [
    ({"execution_kind": "phased"}, True), ({"execution_kind": "phased_fragment"}, False), ({}, False)])
def test_only_a_phased_draft_may_be_stored_invalid(definition, allowed):
    assert flow_draft_service.draft_may_be_invalid(definition) is allowed
