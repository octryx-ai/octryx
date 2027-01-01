"""The classification owns its level order and imports none of the services built on it."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.services.data_classification.levels import BUILTIN_LEVELS, LevelDef, LevelRegistry, candidate_registry
from app.services.data_classification.policy_matrix import level_rules, load_classification_policy
from app.services.data_classification.policy_matrix_admin import policy_payload
from app.services.data_classification.policy_rules import DEFAULT_POLICY, ClassificationPolicyError, default_rules
from app.services.data_classification.policy_validation import normalize_policy_levels
from app.services.data_classification.workspace_section import normalize_data_policy_section
from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import graph_debt, python_edges

PACKAGE = "app.services.data_classification"
ORDER_READERS = ("policy_rules", "policy_validation", "policy_preview", "policy_matrix_admin", "workspace_section")
ADDED = LevelRegistry([*BUILTIN_LEVELS, LevelDef("partner", 250, "Partner")])


@pytest.fixture(scope="module")
def index():
    return index_sources(app_sources())


def test_no_reader_of_the_order_imports_the_gateways_copy(index):
    for name in ORDER_READERS:
        edges = import_edges(index, f"{PACKAGE}.{name}", module_level_only=False)
        assert f"{PACKAGE}.levels" in edges
        assert "app.services.model_gateway.data_policy.classification" not in edges


@pytest.mark.parametrize(("package", "foreign"), [
    ("data_classification", {"agent_gateway", "approval", "knowledge", "model_catalog", "model_gateway",
                             "named_connections", "policy_engine", "classification_policy"}),
    ("content_detection", {"knowledge"}),
    ("compliance_audit", {"knowledge"}),
])
def test_the_package_does_not_import_the_services_built_on_it(index, package, foreign):
    owner = f"app.services.{package}"
    modules = [name for name in index.app_modules if package_of(name) == owner]
    assert modules
    imported = {package_of(edge) for name in modules for edge in import_edges(index, name, module_level_only=False)}
    assert imported.isdisjoint({f"app.services.{name}" for name in foreign})


def test_the_classification_and_its_composition_are_in_no_package_cycle(index):
    graph, _private = python_edges(index)
    owners = {PACKAGE, "app.services.classification_policy"}
    assert owners <= set(graph)
    assert [item for item in sorted(graph_debt(graph)) if owners & set(item.split())] == []


@pytest.mark.asyncio
async def test_the_models_per_level_are_named_by_the_caller_and_other_readers_clear_none(db):
    with pytest.raises(TypeError):
        await load_classification_policy(db)
    named = await load_classification_policy(db, derived_model_aliases={"internal": ("a",)})
    assert named.rules_for("internal").allowed_model_aliases == ("a",)
    rules = await level_rules(db, "internal")
    assert rules.seat_allowed is True and rules.allowed_model_aliases == ()


def test_an_added_level_takes_its_place_in_every_reader():
    listed = [{"level": "partner", "rules": {"seat_allowed": False}}]
    with candidate_registry(ADDED):
        payload = policy_payload(DEFAULT_POLICY, can_edit=False, model_aliases=[])
        assert [(item["level"], item["rank"]) for item in payload["levels"]][1:3] == [("internal", 200),
                                                                                    ("partner", 250)]
        assert normalize_policy_levels(listed) == {"partner": {"seat_allowed": False}}
        assert normalize_data_policy_section({"classification": " Partner "}) == {"classification": "partner"}
    with pytest.raises(ClassificationPolicyError):
        normalize_policy_levels(listed)
    with pytest.raises(HTTPException):
        normalize_data_policy_section({"classification": "partner"})


@pytest.mark.parametrize("level", [None, "", "no-such-level", ["internal"]])
def test_an_unknown_level_stays_refused_and_gets_no_seat(level):
    assert default_rules(level).seat_allowed is False
    with pytest.raises(ClassificationPolicyError):
        normalize_policy_levels([{"level": level, "rules": {}}])


def test_the_rank_ignores_case_and_surrounding_space():
    assert default_rules(" Internal ").seat_allowed is True
    assert default_rules(" Confidential ").seat_allowed is False
