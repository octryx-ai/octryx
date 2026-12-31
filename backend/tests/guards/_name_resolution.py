"""Resolve names, aliases and literal dynamic imports of one module to the dotted path they stand for."""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator

Relative = Callable[[int, str | None], str]
_LOADER_HOMES = frozenset({"importlib", "importlib.util", "builtins", "pkgutil"})
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_SCOPES = (*_FUNCTIONS, *_COMPREHENSIONS, ast.ClassDef)
# None marks a local name that hides an imported one.
Scope = dict[str, str | None]


def argument(call: ast.Call, position: int, keyword: str) -> ast.expr | None:
    if len(call.args) > position:
        return call.args[position]
    return next((item.value for item in call.keywords if item.arg == keyword), None)


def literal_text(node: ast.expr | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def absolute_target(call: ast.Call, relative: Relative) -> str | None:
    name = literal_text(argument(call, 0, "name"))
    if name is None:
        return None
    level = len(name) - len(name.lstrip("."))
    if not level:
        return name
    package = literal_text(argument(call, 1, "package"))
    if package is None:
        return relative(level, name.lstrip(".") or None)
    parts = package.split(".")
    return ".".join([*parts[:len(parts) - level + 1], *filter(None, [name.lstrip(".")])])


def _own_nodes(root: ast.AST) -> Iterator[ast.AST]:
    if isinstance(root, _FUNCTIONS):
        stack = list(root.body) if isinstance(root.body, list) else [root.body]
    elif isinstance(root, ast.ClassDef):
        stack = list(root.body)
    else:
        stack = list(ast.iter_child_nodes(root))
    stack.reverse()
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, _FUNCTIONS):
            outer = [node.args, *getattr(node, "decorator_list", []), getattr(node, "returns", None)]
            stack.extend(item for item in outer if item is not None)
        elif isinstance(node, ast.ClassDef):
            stack.extend([*node.decorator_list, *node.bases, *node.keywords])
        elif not isinstance(node, _COMPREHENSIONS):
            stack.extend(reversed(list(ast.iter_child_nodes(node))))


class ResolvedNames:
    def __init__(self, tree: ast.Module, relative: Relative) -> None:
        self._relative = relative
        self._paths: dict[ast.AST, str] = {}
        self._visit(tree, [])

    def path(self, node: ast.AST) -> str | None:
        return self._paths.get(node)

    def loader(self, call: ast.Call) -> str:
        home, _, name = (self.path(call.func) or "").rpartition(".")
        if home in _LOADER_HOMES:
            return name
        func = call.func
        return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""

    def private_attributes(self) -> Iterator[tuple[str, str]]:
        for node, path in self._paths.items():
            owner, _, name = path.rpartition(".")
            if isinstance(node, ast.Attribute | ast.Call) and owner and is_private(name):
                yield owner, name

    def _visit(self, root: ast.AST, outer: list[Scope]) -> None:
        nodes = list(_own_nodes(root))
        scope = self._bindings(root, nodes)
        scopes = [*outer, scope]
        for node in nodes:
            if isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr) and node.value is not None:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                path = self._resolve(node.value, scopes)
                for target in targets:
                    if path and isinstance(target, ast.Name) and scope.get(target.id) is None:
                        scope[target.id] = path
        for node in nodes:
            if isinstance(node, ast.Name | ast.Attribute | ast.Call) and (path := self._resolve(node, scopes)):
                self._paths[node] = path
        # Functions inside a class do not see the names of the class body.
        visible = outer if isinstance(root, ast.ClassDef) else scopes
        for node in nodes:
            if isinstance(node, _SCOPES):
                self._visit(node, visible)

    def _bindings(self, root: ast.AST, nodes: list[ast.AST]) -> Scope:
        scope: Scope = {}
        shared: set[str] = set()
        if isinstance(root, _FUNCTIONS):
            args = root.args
            named = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
            scope.update({item.arg: None for item in named if item is not None})
        for node in nodes:
            if isinstance(node, ast.Global | ast.Nonlocal):
                shared.update(node.names)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                scope.setdefault(node.id, None)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                scope.setdefault(node.name, None)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    scope[alias.asname or alias.name.partition(".")[0]] = (
                        alias.name if alias.asname else alias.name.partition(".")[0])
            elif isinstance(node, ast.ImportFrom):
                base = self._relative(node.level, node.module) if node.level else node.module
                scope.update({alias.asname or alias.name: f"{base}.{alias.name}" for alias in node.names})
        return {name: path for name, path in scope.items() if path is not None or name not in shared}

    def _resolve(self, node: ast.AST, scopes: list[Scope]) -> str | None:
        if isinstance(node, ast.Name):
            found = next((scope[node.id] for scope in reversed(scopes) if node.id in scope), "")
            return found or ("builtins.__import__" if found == "" and node.id == "__import__" else None)
        if isinstance(node, ast.Attribute):
            owner = self._resolve(node.value, scopes)
            return f"{owner}.{node.attr}" if owner else None
        if not isinstance(node, ast.Call):
            return None
        if isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) > 1:
            owner, name = self._resolve(node.args[0], scopes), literal_text(node.args[1])
            return f"{owner}.{name}" if owner and name else None
        if self._resolve(node.func, scopes) == "importlib.import_module":
            return absolute_target(node, self._relative)
        return None


def is_private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))
