"""Track individual boundary violations so a new back edge cannot hide inside a large cycle."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import (
    LITERAL_IMPORT_CALLS,
    ModuleIndex,
    app_sources,
    index_sources,
    literal_import_targets,
    resolved_names,
)
from tests.guards._private_imports import private_references
from tests.guards._support import REPO_ROOT

BASELINE = Path(__file__).with_name("module_boundaries.txt")


def graph_debt(graph: dict[str, set[str]]) -> set[str]:
    debt = set()
    for component in cycles(graph):
        members = set(component)
        for source in members:
            debt.update(f"cycle {source} -> {target}" for target in graph[source] & members if source != target)
    return debt


def python_edges(index: ModuleIndex) -> tuple[dict[str, set[str]], set[str]]:
    graph: dict[str, set[str]] = {}
    private = set()
    for module in index.app_modules:
        origin = package_of(module)
        edges = import_edges(index, module, module_level_only=False)
        names = resolved_names(index, module)
        private.update(private_references(index, module))
        for node in ast.walk(index.trees[module]):
            if isinstance(node, ast.Call) and names.loader(node) in LITERAL_IMPORT_CALLS:
                edges.update(literal_import_targets(index, module, node) or ())
        graph.setdefault(origin, set())
        for edge in edges:
            if edge not in index.trees or package_of(edge) == origin:
                continue
            graph[origin].add(package_of(edge))
            if any(piece.startswith("_") for piece in edge.split(".")):
                private.add(f"private {module} -> {edge}")
    return graph, private


def web_debt() -> set[str]:
    output = subprocess.check_output(["node", "scripts/moduleBoundaries.mjs"], cwd=REPO_ROOT / "frontend/chat")
    inventory = json.loads(output)
    edges = {file: set(imports) for file, imports in inventory["edges"].items()}
    debt = graph_debt(edges) | set(inventory["debt"])
    areas: dict[str, set[str]] = {}
    for file, imports in edges.items():
        area = file.split("/")[0]
        areas.setdefault(area, set()).update(target.split("/")[0] for target in imports)
    return debt | graph_debt(areas)


def regressions(current: set[str], expected: set[str]) -> list[str]:
    return [f"new: {item}" for item in sorted(current - expected)] + [
        f"remove: {item}" for item in sorted(expected - current)
    ]


def inventory() -> set[str]:
    graph, private = python_edges(index_sources(app_sources()))
    return {f"python {item}" for item in private | graph_debt(graph)} | {f"web {item}" for item in web_debt()}


def expanded_exceptions(current: set[str], previous: set[str]) -> list[str]:
    def limits(rows):
        return {key: int(value) for row in rows if row.startswith(("web file ", "web function "))
                for key, _, value in [row.rpartition(" ")]}

    old = limits(previous)
    reduced = {f"{key} {limit}" for key, limit in limits(current).items() if limit <= old.get(key, 0)}
    return sorted(current - previous - reduced)


def base_exceptions(ref: str) -> set[str] | None:
    path = BASELINE.relative_to(REPO_ROOT).as_posix()
    if not subprocess.check_output(["git", "ls-tree", ref, "--", path], cwd=REPO_ROOT):
        return None  # First adoption of the inventory.
    return set(subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=REPO_ROOT, text=True).splitlines())


if __name__ == "__main__":
    found = inventory()
    if sys.argv[1:] == ["--print"]:
        print("\n".join(sorted(found)))
    else:
        problems = regressions(found, set(BASELINE.read_text().splitlines()))
        if ref := os.environ.get("OCTRYX_BASE_SHA"):
            prior = base_exceptions(ref)
            if prior is not None:
                problems.extend(f"expanded exception: {item}" for item in expanded_exceptions(found, prior))
        if problems:
            raise SystemExit("\n".join(problems))
        print(f"Module boundaries checked against {len(found)} existing exceptions.")
