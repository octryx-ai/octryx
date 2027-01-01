"""Lexical name bindings of one Python module, collected from its AST."""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath

CallSpan = tuple[int, int, int, int]


@dataclass(frozen=True)
class Binding:
    kind: str
    path: tuple[str, ...] = ()
    module_length: int = 0
    relative: bool = False


VALUE = Binding("value")


class Scope:
    def __init__(self, path: tuple[str, ...] = (), parent: Scope | None = None, *, is_class: bool = False) -> None:
        self.path = path
        self.parent = parent
        self.is_class = is_class
        self._bindings: dict[str, set[Binding]] = {}

    def bind(self, name: str, binding: Binding) -> None:
        self._bindings.setdefault(name, set()).add(binding)

    def owns(self, name: str) -> bool:
        return name in self._bindings

    # A name bound in more than one way is an opaque value: which binding a call sees is not static.
    def lookup(self, name: str) -> Binding | None:
        scope: Scope | None = self
        while scope is not None:
            found = scope._bindings.get(name)
            if found and (scope is self or not scope.is_class):
                return next(iter(found)) if len(found) == 1 else VALUE
            scope = scope.parent
        return None


def call_span(node: ast.Call) -> CallSpan:
    return (node.lineno, node.col_offset, node.end_lineno or 0, node.end_col_offset or 0)


def dotted_name(node: ast.AST) -> tuple[str, ...]:
    names: list[str] = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    return (node.id, *reversed(names)) if isinstance(node, ast.Name) else ()


class PythonModule:
    def __init__(self, path: str, text: str) -> None:
        self.path = path
        self.scope = Scope()
        self.calls: dict[CallSpan, tuple[ast.expr, Scope]] = {}
        self.classes: dict[tuple[str, ...], tuple[list[ast.expr], Scope]] = {}
        self.imports: set[Binding] = set()
        self.stars: list[Binding] = []
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError:
            return
        self._walk(tree, self.scope)

    def _walk_all(self, nodes: Iterable[ast.AST], scope: Scope) -> None:
        for node in nodes:
            self._walk(node, scope)

    def _walk(self, node: ast.AST, scope: Scope) -> None:
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                self._function(node, scope)
                return
            case ast.ClassDef():
                self._class(node, scope)
                return
            case ast.Lambda() | ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
                scope = Scope(scope.path, scope)
            case ast.Import() | ast.ImportFrom():
                self._import(node, scope)
            case ast.Global(names=names):
                for name in names:
                    self.scope.bind(name, VALUE)
            case ast.Nonlocal(names=names):
                for name in names:
                    (scope.parent or scope).bind(name, VALUE)
            case (
                ast.Name(id=str(name), ctx=ast.Store() | ast.Del())
                | ast.arg(arg=str(name))
                | ast.ExceptHandler(name=str(name))
                | ast.MatchAs(name=str(name))
                | ast.MatchStar(name=str(name))
                | ast.MatchMapping(rest=str(name))
            ):
                scope.bind(name, VALUE)
            case ast.Call():
                self.calls[call_span(node)] = (node.func, scope)
        self._walk_all(list(ast.iter_child_nodes(node)), scope)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, scope: Scope) -> None:
        path = (*scope.path, node.name)
        scope.bind(node.name, Binding("definition", path))
        arguments = node.args
        positional = [*arguments.posonlyargs, *arguments.args]
        rest = [*arguments.kwonlyargs, *(arg for arg in (arguments.vararg, arguments.kwarg) if arg)]
        annotations = [arg.annotation for arg in (*positional, *rest) if arg.annotation]
        defaults = [default for default in (*arguments.defaults, *arguments.kw_defaults) if default]
        returns = [node.returns] if node.returns else []
        self._walk_all([*node.decorator_list, *defaults, *annotations, *returns], scope)

        body = Scope(path, scope)
        is_static = any(dotted_name(decorator) == ("staticmethod",) for decorator in node.decorator_list)
        for position, arg in enumerate((*positional, *rest)):
            is_receiver = scope.is_class and not is_static and position == 0 and bool(positional)
            body.bind(arg.arg, Binding("receiver", scope.path) if is_receiver else VALUE)
        self._walk_all(list(node.body), body)

    def _class(self, node: ast.ClassDef, scope: Scope) -> None:
        path = (*scope.path, node.name)
        scope.bind(node.name, Binding("definition", path))
        body = Scope(path, scope, is_class=True)
        self.classes[path] = (node.bases, body)
        self._walk_all([*node.decorator_list, *node.bases, *node.keywords], scope)
        self._walk_all(node.body, body)

    def _import(self, node: ast.Import | ast.ImportFrom, scope: Scope) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                module = tuple(alias.name.split("."))
                path = module if alias.asname else module[:1]
                self._bind_import(scope, alias.asname or module[0], Binding("import", path, len(path)))
                self.imports.add(Binding("import", module, len(module)))
            return
        module = tuple(node.module.split(".")) if node.module else ()
        if node.level:
            directory = PurePosixPath(self.path).parts[:-1]
            kept = len(directory) - (node.level - 1)
            module = (*directory[:kept], *module) if kept >= 0 else ()
        for alias in node.names:
            if alias.name == "*":
                self.stars.append(Binding("import", module, len(module), bool(node.level)))
                continue
            binding = Binding("import", (*module, alias.name), len(module), bool(node.level))
            self._bind_import(scope, alias.asname or alias.name, binding)

    def _bind_import(self, scope: Scope, name: str, binding: Binding) -> None:
        scope.bind(name, binding)
        self.imports.add(binding)


__all__ = ["VALUE", "Binding", "PythonModule", "Scope", "call_span", "dotted_name"]
