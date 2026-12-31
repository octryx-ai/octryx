"""Offline Python dependency graph built from the standard-library AST.

Source is parsed, never imported or executed. An edge is emitted only when names
resolve statically to exactly one provided definition; anything else is counted in
``warnings``. An edge's source depends on its target.
"""

from __future__ import annotations

import ast
import warnings as python_warnings
from collections.abc import Mapping
from typing import Any

from .python_definitions import DefinitionCollector
from .python_model import Binding, Module, ModulePaths, Scope, graph_node, join_key, split_path

LIMITATIONS = (
    "Static analysis only: inheritance, subclass overrides, instance types, decorator effects, "
    "monkeypatching and dynamic imports are not modeled; import roots are inferred from file paths."
)


class _Resolver:
    def __init__(self, paths: ModulePaths, modules: dict[str, Module]) -> None:
        self.paths = paths
        self.modules = modules

    def module_member(self, key: str, name: str) -> Binding | None:
        seen: set[tuple[str, str]] = set()
        while (key, name) not in seen:
            seen.add((key, name))
            module = self.modules.get(key)
            child = join_key(key, name)
            has_child = self.paths.known(child) and (module is None or module.is_package)
            submodule = ("module", child) if has_child else None
            if module is None:
                return submodule
            scope = module.scopes[0]
            if scope.has_star:
                return None
            if name not in scope.bindings:
                return submodule
            binding = scope.only(name)
            if binding == ("from", key, name):
                return submodule
            # A submodule and an unrelated package attribute compete for the same name.
            if binding is None or (has_child and binding[:2] != ("from", child)):
                return None
            if binding[0] != "from":
                return binding
            _, key, name = binding
        return None

    def _lookup(self, scope: Scope, name: str) -> Binding | None:
        current: Scope | None = scope
        while current is not None:
            if current.has_star:
                return None
            # Class names are visible only in the class body itself, and not in its lambdas.
            if name in current.bindings and (current.kind != "class" or current is scope):
                binding = None if current.kind == "class" else current.only(name)
                return self.module_member(*binding[1:]) if binding and binding[0] == "from" else binding
            current = current.parent
        return None

    def call_target(self, call: ast.Call, scope: Scope, module: Module) -> str | None:
        expression, attributes = call.func, []
        while isinstance(expression, ast.Attribute):
            attributes.append(expression.attr)
            expression = expression.value
        if not isinstance(expression, ast.Name) or not module.stored_attributes.isdisjoint(attributes):
            return None
        entity = self._lookup(scope, expression.id)
        for name in reversed(attributes):
            if entity is None:
                return None
            if entity[0] == "module":
                entity = self.module_member(entity[1], name)
            elif entity[0] in {"symbol", "self"} and entity[1].scope.kind == "class":
                entity = entity[1].scope.only(name)
                if entity is not None and entity[0] != "symbol":
                    return None
            else:
                return None
        return entity[1].id if entity is not None and entity[0] == "symbol" else None


def _parse(text: str) -> ast.Module | None:
    try:
        with python_warnings.catch_warnings():
            # Compiler warnings can echo source lines to stderr.
            python_warnings.simplefilter("ignore")
            return ast.parse(text.removeprefix("\ufeff"))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def python_graph(files: Mapping[str, str]) -> dict[str, Any]:
    """Return ``nodes``, ``edges`` and ``warnings`` for relative POSIX paths mapped to source text.

    Output holds paths, identifiers and line numbers, never source lines, literals or comments.
    """
    paths = ModulePaths([path for path in files if path.endswith(".py")])
    nodes: list[dict[str, Any]] = []
    messages = [LIMITATIONS]
    parsed: list[Module] = []
    for path in sorted(files):
        text = files[path]
        line_count = max(1, text.count("\n") + (not text.endswith("\n")))
        nodes.append(graph_node(f"file:{path}", path, split_path(path)[1], "file", 1, line_count))
        if not path.endswith(".py"):
            messages.append(f"{path}: not a .py file; no symbols extracted")
            continue
        tree = _parse(text)
        if tree is None:
            messages.append(f"{path}: could not be parsed; no symbols extracted")
            continue
        parsed.append(DefinitionCollector(path, tree, paths, nodes).module)

    by_path = {module.path: module for module in parsed}
    resolver = _Resolver(paths, {key: by_path[path] for key, path in paths.files.items() if path in by_path})
    edges: dict[str, dict[str, Any]] = {}

    def add(source: str, target: str, relation: str, line: int) -> None:
        edge_id = f"{relation}:{source}->{target}@{line}"
        edges[edge_id] = {
            "id": edge_id,
            "source_node_id": source,
            "target_node_id": target,
            "relation": relation,
            "confidence": "EXTRACTED",
            "line": line,
        }

    for module in parsed:
        source = f"file:{module.path}"
        for key, name, line in module.imports:
            member = resolver.module_member(key, name) if name else None
            for target in (key, member[1] if member and member[0] == "module" else None):
                if target in paths.files and paths.files[target] != module.path:
                    add(source, f"file:{paths.files[target]}", "imports", line)
        unresolved = 0
        for scope in module.scopes:
            for call in scope.calls:
                target_id = resolver.call_target(call, scope, module)
                if target_id is None:
                    unresolved += 1
                else:
                    add(scope.owner_id, target_id, "calls", call.lineno)
        if unresolved:
            messages.append(f"{module.path}: {unresolved} builtin, external, dynamic or ambiguous call(s) omitted")

    ordered = sorted(edges.values(), key=lambda edge: (edge["source_node_id"], edge["line"], edge["id"]))
    return {"nodes": nodes, "edges": ordered, "warnings": messages}


__all__ = ["python_graph"]
