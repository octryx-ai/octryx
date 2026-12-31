"""The tools share no package cycle with the services whose vocabulary and actions they use."""

from __future__ import annotations

from collections import deque

import pytest

from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

TOOLS = "app.tools"


@pytest.fixture(scope="module")
def edges() -> dict[str, dict[str, str]]:
    # package -> imported package -> one module import that makes the edge
    index = index_sources(app_sources())
    found: dict[str, dict[str, str]] = {}
    for module in index.app_modules:
        for target in import_edges(index, module, module_level_only=False):
            if package_of(target) != package_of(module):
                found.setdefault(package_of(module), {}).setdefault(package_of(target), f"{module} -> {target}")
    return found


def _way_back(edges: dict[str, dict[str, str]], start: str) -> list[str]:
    queue, seen = deque([(start, [])]), {start}
    while queue:
        package, path = queue.popleft()
        for target, example in edges.get(package, {}).items():
            if target == TOOLS:
                return [*path, example]
            if target not in seen:
                seen.add(target)
                queue.append((target, [*path, example]))
    return []


@pytest.mark.parametrize("service", [
    "flows", "model_gateway", "prompt_catalog", "secure_work", "tool_config", "workflow_checks", "workflow_runs",
])
def test_the_tools_share_no_cycle_with(edges, service):
    package = f"app.services.{service}"
    if package in edges[TOOLS]:
        assert _way_back(edges, package) == [], edges[TOOLS][package]
