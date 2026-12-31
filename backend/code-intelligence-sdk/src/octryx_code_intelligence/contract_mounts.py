"""Trace literal router registration from an application to a local handler, without importing code."""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from .contract_model import MAX_ROUTE_CHARS, normalize_route
from .contract_python_ast import _APP, _ROUTER, _VERBS, _argument, _bound_names, _Module, _prefix
from .python_model import FUNCTION_NODES, ModulePaths, join_key, own_nodes, split_path
from .resources import MAX_FILE_CHARS, MAX_TOTAL_CHARS

Owner = tuple[str, str]  # source path, name in the defining module
Prefixes = dict[tuple[str, int], str]  # (owner, handler line) in one source
_MAX_DEPTH = 32


@dataclass(frozen=True, slots=True)
class _Mount:
    parent: Owner
    prefix: str
    line: int


def _literal_prefix(call: ast.Call) -> str | None:
    prefix = _prefix(call)
    if prefix and (prefix.endswith("/") or normalize_route(prefix) is None):
        return None
    return prefix


class _Imports:
    def __init__(self, path: str, paths: ModulePaths, bindings: Counter[str], packages: set[str]) -> None:
        self.packages = packages
        self.path = path
        self.paths = paths
        self.directory = split_path(path)[0]
        self.bindings = bindings
        self.names: dict[str, tuple[str, str, list[str]]] = {}

    def add(self, node: ast.Import | ast.ImportFrom) -> None:
        for alias in node.names:
            if isinstance(node, ast.ImportFrom):
                base = self.paths.from_base(node, self.directory)
                local, field, tail = alias.asname or alias.name, alias.name, []
            else:
                base = self.paths.absolute(alias.name, self.directory)
                name, *tail = alias.name.split(".")
                local, field = alias.asname or name, ""
                if alias.asname:
                    tail = []
            if base is not None and self.bindings[local] == 1:
                self.names[local] = base, field, tail

    def resolve(self, node: ast.expr | None) -> Owner | None:
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name) or self.bindings[node.id] != 1:
            return None
        if node.id not in self.names:
            return None if parts else (self.path, node.id)
        base, field, tail = self.names[node.id]
        if field and not parts:
            parts.append(field)
        elif field:
            # A package attribute may hide the sibling module of the same name.
            if base in self.packages:
                return None
            base = join_key(base, field)
        if not parts or parts[:0:-1] != tail:
            return None
        path = self.paths.files.get(base)
        return (path, parts[0]) if path else None


class _Registrations:
    def __init__(self, paths: ModulePaths, files: Mapping[str, str]) -> None:
        self.packages = {key for key in paths.packages if files[paths.files[key]].strip()}
        self.paths = paths
        self.apps: set[Owner] = set()
        self.routers: dict[Owner, str] = {}
        self.mounts: dict[Owner, _Mount] = {}
        self.invalid: set[Owner] = set()
        self.handlers: list[tuple[Owner, int]] = []

    def scan(self, path: str, tree: ast.Module) -> None:
        bindings = Counter(name for node in own_nodes(tree.body) for name in _bound_names(node))
        if "*" in bindings or self.paths.absolute("fastapi", split_path(path)[0]) is not None:
            return
        imports = _Imports(path, self.paths, bindings, self.packages)
        module = _Module(
            ast.Module(body=[s for s in tree.body if isinstance(s, (ast.Import, ast.ImportFrom))], type_ignores=[])
        )
        definitions: set[str] = set()
        for statement in tree.body:
            if isinstance(statement, (ast.Import, ast.ImportFrom)):
                imports.add(statement)
                definitions.update(
                    name for alias in statement.names for name in _bound_names(alias) if bindings[name] == 1
                )
            for name, call in module._assigned(statement):
                if bindings[name] == 1:
                    self._owner((path, name), call, module, definitions)
            if isinstance(statement, FUNCTION_NODES) and bindings[statement.name] == 1:
                self._handlers(statement, imports)
            if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
                self._register(statement.value, imports)
        self._reject_dynamic(tree, imports)

    def _handlers(self, node: ast.FunctionDef | ast.AsyncFunctionDef, imports: _Imports) -> None:
        # An inner decorator may replace the function before the route is registered.
        for call in reversed(node.decorator_list):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                break
            if call.func.attr not in _VERBS and call.func.attr != "api_route":
                break
            owner = imports.resolve(call.func.value)
            if not owner or owner[0] != imports.path or owner not in self.routers and owner not in self.apps:
                break
            self.handlers.append((owner, node.lineno))

    def _owner(self, owner: Owner, call: ast.Call, module: _Module, definitions: set[str]) -> None:
        symbol = call.func
        while isinstance(symbol, ast.Attribute):
            symbol = symbol.value
        if not isinstance(symbol, ast.Name) or symbol.id not in definitions or call.args:
            return
        kind = module._dotted(call.func)
        if kind == _APP and not any(k.arg in (None, "root_path", "routes") for k in call.keywords):
            self.apps.add(owner)
        if kind == _ROUTER and (prefix := _literal_prefix(call)) is not None:
            self.routers[owner] = prefix

    def _register(self, call: ast.Call, imports: _Imports) -> None:
        if not isinstance(call.func, ast.Attribute) or call.func.attr != "include_router":
            return
        child = imports.resolve(_argument(call, 0, "router"))
        if not child:
            return
        parent = imports.resolve(call.func.value)
        prefix = _literal_prefix(call)
        if (
            child in self.mounts
            or not parent
            or parent[0] != imports.path
            or parent not in self.apps
            and parent not in self.routers
            or prefix is None
            or len(call.args) > 1
            or call.args
            and any(k.arg == "router" for k in call.keywords)
        ):
            self.invalid.add(child)
        else:
            self.mounts[child] = _Mount(parent, prefix, call.lineno)

    def _reject_dynamic(self, tree: ast.Module, imports: _Imports) -> None:
        direct = {item.value for item in tree.body if isinstance(item, ast.Expr)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                if node.attr == "routes" or (
                    isinstance(node.ctx, (ast.Store, ast.Del))
                    and node.attr in {"prefix", "root_path", "include_router"}
                ):
                    if owner := imports.resolve(node.value):
                        self.invalid.add(owner)
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr == "mount":
                if target := imports.resolve(_argument(node, 1, "app")):
                    self.invalid.add(target)
            if node.func.attr == "include_router" and node not in direct:
                if child := imports.resolve(_argument(node, 0, "router")):
                    self.invalid.add(child)

    def _chain(self, owner: Owner, line: int) -> str | None:
        prefix = ""
        seen = set()
        for _ in range(_MAX_DEPTH):
            if owner in seen or owner in self.invalid:
                return None
            if owner in self.apps:
                return prefix
            seen.add(owner)
            mount = self.mounts.get(owner)
            if owner not in self.routers or not mount:
                return None
            # include_router copies existing routes. A later registration cannot change that copy.
            if mount.parent[0] == owner[0] and line >= mount.line:
                return None
            prefix = mount.prefix + self.routers[owner] + prefix
            if len(prefix) > MAX_ROUTE_CHARS:
                return None
            owner, line = mount.parent, mount.line
        return None

    def resolved(self) -> dict[str, Prefixes]:
        result: dict[str, Prefixes] = defaultdict(dict)
        for owner, line in self.handlers:
            if (prefix := self._chain(owner, line)) is not None:
                result[owner[0]][owner[1], line] = prefix
        return dict(result)


def python_prefixes(files: Mapping[str, str]) -> dict[str, Prefixes]:
    """Index only unconditional registrations in these exact files. Unsupported composition stays open."""
    paths = [path for path in files if path.endswith(".py")]
    registrations = _Registrations(ModulePaths(paths), files)
    remaining = MAX_TOTAL_CHARS
    for path in sorted(paths):
        text = files[path]
        if not any(
            marker in text
            for marker in ("FastAPI", "APIRouter", "include_router", ".mount", ".routes", ".prefix", ".root_path")
        ):
            continue
        remaining -= len(text)
        if remaining < 0 or len(text) > MAX_FILE_CHARS:
            return {}
        try:
            registrations.scan(path, ast.parse(text))
        except (SyntaxError, ValueError, RecursionError):
            continue
    return registrations.resolved()
