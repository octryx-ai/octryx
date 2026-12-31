"""Shared Python binding and HTTP syntax analysis. Source is parsed, never imported."""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from collections.abc import Iterator

from .contract_model import METHODS, Evidence, normalize_route, url_route

_VERBS = {method.lower(): method for method in METHODS}
_LIBRARIES = ("requests", "httpx")
_CLIENTS = frozenset({"requests.Session", "requests.session", "httpx.Client", "httpx.AsyncClient"})
_APP = "fastapi.FastAPI"
_ROUTER = "fastapi.APIRouter"


def _bound_names(node: ast.AST) -> Iterator[str]:
    if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
        yield node.id
    elif isinstance(node, ast.arg):
        yield node.arg
    elif isinstance(node, ast.alias):
        yield node.asname or node.name.split(".")[0]
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        yield node.name
    elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest:
        yield node.rest


def _argument(call: ast.Call, position: int, name: str) -> ast.expr | None:
    if any(isinstance(arg, ast.Starred) for arg in call.args[: position + 1]):
        return None
    if len(call.args) > position:
        return call.args[position]
    return next((item.value for item in call.keywords if item.arg == name), None)


def _text(node: ast.expr | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _url_parts(node: ast.expr | None) -> list[str | None]:
    if isinstance(node, ast.JoinedStr):
        return [_text(value) for value in node.values]
    text = _text(node)
    return [] if text is None else [text]


def _prefix(call: ast.Call) -> str | None:
    """Return the literal prefix, an empty one when absent, or None when it is not known."""
    if any(item.arg is None for item in call.keywords):
        return None
    value = next((item.value for item in call.keywords if item.arg == "prefix"), None)
    return "" if value is None else _text(value)


class _Module:
    """Names count only when every binding in the file agrees, so a shadowed name is never trusted."""

    def __init__(self, tree: ast.Module) -> None:
        self._nodes = list(ast.walk(tree))
        self._bindings = Counter(name for node in self._nodes for name in _bound_names(node))
        if "*" in self._bindings:
            raise ValueError("wildcard import hides name bindings")
        self._imports = self._read_imports()
        values: dict[str, list[ast.Call]] = defaultdict(list)
        for node in self._nodes:
            for target, value in self._assigned(node):
                values[target].append(value)
        self._values = {name: calls for name, calls in values.items() if len(calls) == self._bindings[name]}

    def _read_imports(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for node in self._nodes:
            if isinstance(node, ast.Import):
                names = [(a.asname or a.name.split(".")[0], a.name if a.asname else a.name.split(".")[0])
                         for a in node.names]  # fmt: skip
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [(a.asname or a.name, f"{node.module}.{a.name}") for a in node.names]
            else:
                continue
            found.update((local, target) for local, target in names if self._bindings[local] == 1)
        return found

    @staticmethod
    def _assigned(node: ast.AST) -> Iterator[tuple[str, ast.Call]]:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.withitem):
            target, value = node.optional_vars, node.context_expr
        else:
            return
        if isinstance(target, ast.Name) and isinstance(value, ast.Call):
            yield target.id, value

    def _dotted(self, node: ast.expr) -> str | None:
        names = []
        while isinstance(node, ast.Attribute):
            names.append(node.attr)
            node = node.value
        root = self._imports.get(node.id) if isinstance(node, ast.Name) else None
        return None if root is None else ".".join([root, *reversed(names)])

    def _http_verb(self, function: ast.expr) -> str | None:
        name = self._dotted(function)
        if name is not None:
            library, _, verb = name.partition(".")
            return verb if library in _LIBRARIES else None
        if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
            created = self._values.get(function.value.id, ())
            if created and all(self._dotted(call.func) in _CLIENTS for call in created):
                return function.attr
        return None

    def calls(self) -> Iterator[Evidence | None]:
        for node in self._nodes:
            if not isinstance(node, ast.Call):
                continue
            verb = self._http_verb(node.func)
            if verb == "request":
                method = (_text(_argument(node, 0, "method")) or "").upper()
                url = _argument(node, 1, "url")
            elif verb in _VERBS:
                method, url = _VERBS[verb], _argument(node, 0, "url")
            else:
                continue
            found = url_route(_url_parts(url), root_relative=False)
            if found is None or method not in METHODS:
                yield None
            else:
                yield Evidence("consumer", method, found[0], node.lineno, found[1])

    def _single(self, name: str, constructor: str) -> ast.Call | None:
        created = self._values.get(name, ())
        return created[0] if len(created) == 1 and self._dotted(created[0].func) == constructor else None

    def _mount(self, name: str, prefix: str | None) -> tuple[str, bool] | None:
        if prefix is not None:
            return prefix, True
        if self._single(name, _APP):
            return "", False
        if created := self._single(name, _ROUTER):
            return _prefix(created) or "", False
        return None

    @staticmethod
    def _route_methods(call: ast.Call, verb: str) -> list[str | None]:
        if verb in _VERBS:
            return [_VERBS[verb]]
        value = next((item.value for item in call.keywords if item.arg == "methods"), None)
        if not isinstance(value, (ast.List, ast.Tuple, ast.Set)) or not value.elts:
            return [None]
        methods = [(_text(item) or "").upper() for item in value.elts]
        return [method if method in METHODS else None for method in dict.fromkeys(methods)]

    def routes(self, prefixes: dict[tuple[str, int], str]) -> Iterator[Evidence | None]:
        for node in self._nodes:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for call in node.decorator_list:
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                        and isinstance(call.func.value, ast.Name)):  # fmt: skip
                    continue
                owner, verb = call.func.value.id, call.func.attr
                if verb not in _VERBS and verb != "api_route":
                    continue
                mount = self._mount(owner, prefixes.get((owner, node.lineno)))
                if mount is None:
                    continue
                prefix, complete = mount
                path = _text(_argument(call, 0, "path"))
                if (
                    path is None
                    or path
                    and not path.startswith("/")
                    or len(call.args) > 1
                    or any(k.arg is None or (call.args and k.arg == "path") for k in call.keywords)
                ):
                    yield None
                    continue
                route = normalize_route(prefix + path)
                for method in self._route_methods(call, verb):
                    if route is None or method is None:
                        yield None
                    else:
                        yield Evidence("provider", method, route, call.lineno, complete, node.name, node.lineno)
