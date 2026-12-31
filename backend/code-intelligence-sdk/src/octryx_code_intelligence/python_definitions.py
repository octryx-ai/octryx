"""Collect the definitions, bindings, imports and calls of one parsed Python file."""

from __future__ import annotations

import ast
from collections import Counter
from typing import Any

from .python_model import (
    FUNCTION_NODES,
    OTHER,
    Module,
    ModulePaths,
    Scope,
    Symbol,
    argument_list,
    graph_node,
    own_nodes,
    split_path,
)

_TypeParameter = (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)


class DefinitionCollector:
    """Collects symbols, bindings and call sites for one parsed file."""

    def __init__(self, path: str, tree: ast.Module, paths: ModulePaths, nodes: list[dict[str, Any]]) -> None:
        self.paths = paths
        self.nodes = nodes
        self.directory = split_path(path)[0]
        self.qualnames: Counter[str] = Counter()
        self.module = Module(path, [Scope("module", f"file:{path}")])
        self.pending: list[tuple[Scope, list[ast.stmt]]] = [(self.module.scopes[0], tree.body)]
        while self.pending:
            scope, body = self.pending.pop()
            for node in own_nodes(body):
                self._visit(node, scope)

    def _visit(self, node: ast.AST, scope: Scope) -> None:
        if isinstance(node, (*FUNCTION_NODES, ast.ClassDef)):
            self._define(node, scope)
        elif isinstance(node, ast.Call):
            scope.calls.append(node)
        elif isinstance(node, ast.Import):
            self._import(node, scope)
        elif isinstance(node, ast.ImportFrom):
            self._import_from(node, scope)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            scope.bind(node.id)
        elif isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            self.module.stored_attributes.add(node.attr)
        elif isinstance(node, ast.arg):
            scope.bind(node.arg)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            # Rebinding can happen at any time, so the name is uncertain in every outer scope.
            outer: Scope | None = scope
            while outer is not None:
                for name in node.names:
                    outer.bind(name)
                outer = outer.parent
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar, *_TypeParameter)) and node.name:
            scope.bind(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            scope.bind(node.rest)

    def _define(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, scope: Scope) -> None:
        qualname = f"{scope.qualname}.{node.name}" if scope.qualname else node.name
        self.qualnames[qualname] += 1
        if self.qualnames[qualname] > 1:
            qualname = f"{qualname}#{self.qualnames[qualname]}"
        path = self.module.path
        is_class = isinstance(node, ast.ClassDef)
        inner = Scope("class" if is_class else "function", f"symbol:{path}:{qualname}", qualname, scope)
        inner.symbol = Symbol(inner.owner_id, inner)
        node_type = "class" if is_class else "method" if scope.kind == "class" else "function"
        line_end = node.end_lineno or node.lineno
        self.nodes.append(graph_node(inner.owner_id, path, node.name, node_type, node.lineno, line_end))
        scope.bind(node.name, ("symbol", inner.symbol))
        if not isinstance(node, ast.ClassDef):
            self._bind_arguments(node, scope, inner)
        self.module.scopes.append(inner)
        self.pending.append((inner, node.body))

    @staticmethod
    def _bind_arguments(node: ast.FunctionDef | ast.AsyncFunctionDef, scope: Scope, inner: Scope) -> None:
        for arg in argument_list(node.args):
            inner.bind(arg.arg)
        positional = [*node.args.posonlyargs, *node.args.args]
        decorators = {getattr(item, "id", getattr(item, "attr", "")) for item in node.decorator_list}
        if scope.kind == "class" and positional and "staticmethod" not in decorators:
            inner.bindings[positional[0].arg] = {("self", scope.symbol)}

    def _import(self, node: ast.Import, scope: Scope) -> None:
        for alias in node.names:
            key = self.paths.absolute(alias.name, self.directory)
            if key is not None:
                self.module.imports.append((key, None, node.lineno))
            top = alias.name.split(".")[0]
            bound = key if alias.asname else self.paths.absolute(top, self.directory)
            scope.bind(alias.asname or top, OTHER if bound is None else ("module", bound))

    def _import_from(self, node: ast.ImportFrom, scope: Scope) -> None:
        key = self.paths.from_base(node, self.directory)
        for alias in node.names:
            if key is not None:
                self.module.imports.append((key, alias.name, node.lineno))
            if alias.name == "*":
                scope.has_star = True
            else:
                scope.bind(alias.asname or alias.name, OTHER if key is None else ("from", key, alias.name))
