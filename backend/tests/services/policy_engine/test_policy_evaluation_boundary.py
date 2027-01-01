"""``policy_evaluation`` stays below every service that asks it for a decision; ``policy_engine`` administers it."""

from __future__ import annotations

import ast
import importlib
import subprocess
import sys

import pytest

from app.services.agent_gateway.policy_keys import MAX_TOKENS
from app.services.policy_engine import admin, points
from app.services.policy_evaluation import decision_log, shadow
from app.services.policy_evaluation.entities import MAX_PREFIX_TOKENS
from app.services.policy_evaluation.runtime import reset_policy_runtime
from app.services.policy_evaluation.schema import SCHEMA_PATH
from tests.guards._import_cycles import cycles, import_time_cycles, package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

OWNER = "app.services.policy_evaluation"
ENGINE = "app.services.policy_engine"
OWNED = ("decision_log", "draft_shadow", "engine", "entities", "principals", "request_principal", "schema", "shadow",
         "shadow_record")
JIRA_CLOSED = {"level": "internal", "workspace_id": "ws-1", "connectors": {"jira": "none"}}


def _package(path: str) -> str:
    return package_of(path.removesuffix(".py").removesuffix("/__init__").replace("/", "."))


def _only(sources: dict[str, str], packages: set[str]):
    # Every module stays known as an import target; only the wanted packages are parsed (the app takes 15 s).
    return index_sources({path: text if _package(path) in packages else "" for path, text in sources.items()})


@pytest.fixture(scope="module")
def sources():
    return app_sources()


@pytest.fixture(scope="module")
def reached_graph(sources):
    # The package graph of everything the evaluation package reaches, itself included.
    reached = {OWNER}
    while True:
        graph = python_edges(_only(sources, reached))[0]
        wider = reached.union(*(graph[package] for package in reached))
        if wider == reached:
            return {package: graph[package] for package in reached}
        reached = wider


def test_the_evaluation_package_reaches_no_package_cycle(reached_graph):
    # A cycle through the package, or below it, would lie completely inside what the package reaches.
    assert len(reached_graph) > 3, "the graph is empty: the check would prove nothing"
    assert cycles(reached_graph) == []
    assert ENGINE not in reached_graph


def test_the_split_adds_no_import_time_cycle(sources):
    assert import_time_cycles(_only(sources, {OWNER, ENGINE})) == []


def test_the_evaluation_loads_without_the_policy_administration():
    code = (f"import sys, {OWNER}.shadow, {OWNER}.request_principal\n"
            f"print([name for name in sys.modules if name.startswith('{ENGINE}')])")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip().splitlines()[-1] == "[]"


def _defined_names(text: str) -> set[str]:
    names: set[str] = set()
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(target.id for target in targets if isinstance(target, ast.Name))
    return names


@pytest.mark.parametrize("name", OWNED)
def test_the_administration_defines_no_name_of_the_evaluation_again(sources, name):
    owned = set(importlib.import_module(f"{OWNER}.{name}").__all__)
    assert owned and not [item for item in owned if item.startswith("_")]
    administration = {path: text for path, text in sources.items() if _package(path) == ENGINE}
    assert administration
    again = {(path, item) for path, text in administration.items() for item in _defined_names(text) & owned}
    # The builder's OUTCOMES are what a content rule does (block, mask, ...), not how a comparison ended.
    assert again - {("app/services/policy_engine/builder_content.py", "OUTCOMES")} == set()


@pytest.fixture
def _clean_decisions():
    yield
    reset_policy_runtime()
    shadow.reset_shadow_state()
    decision_log.clear_decision_buffer()


@pytest.mark.asyncio
@pytest.mark.parametrize(("section", "allowed", "determining"), [
    (None, True, ("platform:tool-permit",)),
    (JIRA_CLOSED, False, ("classification:internal:connector:jira:none",)),
])
async def test_the_evaluation_decides_an_administered_question_and_the_status_counts_it(
        db, _clean_decisions, section, allowed, determining):
    decision = shadow.shadow_decision(points.POINT_TOOL_ADMISSION, shadow.LegacyDecision(allowed),
                                      lambda: points.tool_query("add_jira_comment", section, {}))
    assert (decision.outcome, decision.cedar_allowed) == (shadow.OUTCOME_MATCH, allowed)
    assert decision.determining == determining

    status = await admin.engine_status(db)
    assert status["counters"][points.POINT_TOOL_ADMISSION][shadow.OUTCOME_MATCH] == 1
    assert status["latency"]["samples"] == 1


def test_every_token_of_a_gateway_rule_can_match_a_command_prefix():
    assert MAX_PREFIX_TOKENS >= MAX_TOKENS


def test_the_schema_file_is_found_from_the_new_owner():
    assert SCHEMA_PATH.is_file()
