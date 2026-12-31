"""Python call targets proven by lexical scope, imports, re-exports and base classes."""

from __future__ import annotations

import ast
import builtins
import sys
from typing import Any

from .graph_python_scopes import VALUE, Binding, PythonModule, Scope, dotted_name
from .graph_symbol_table import ModuleIndex, RepositorySymbols, Symbol, single

_BUILTIN_METHODS = frozenset(
    name for value in vars(builtins).values() if isinstance(value, type) for name in dir(value)
)
_Seen = frozenset[tuple[str, tuple[str, ...]]]


class PythonCallResolver:
    def __init__(self, symbols: RepositorySymbols) -> None:
        self._symbols = symbols
        self._index = ModuleIndex(symbols.file_texts, suffixes=(".py",), package_file="__init__")
        self._modules: dict[str, PythonModule] = {}
        self._visible: dict[str, set[str]] = {}

    def resolve(self, call: dict[str, Any], path: str) -> tuple[Symbol | None, bool]:
        module = self._module(path)
        site = module.calls.get(call["span"])
        if site is None:
            return None, False
        func, scope = site
        proven = self._reference(module, func, scope, frozenset())
        if proven or not isinstance(func, ast.Attribute) or not self._has_unknown_receiver(module, func, scope):
            return proven, bool(proven)
        return self._visible_method(module, func.attr), False

    def _module(self, path: str) -> PythonModule:
        if path not in self._modules:
            self._modules[path] = PythonModule(path, self._symbols.file_texts.get(path, ""))
        return self._modules[path]

    def _module_file(self, binding: Binding, parts: tuple[str, ...], source_path: str) -> str:
        if binding.relative:
            return self._index.exact(parts)
        if not parts or parts[0] in sys.stdlib_module_names:
            return ""
        return self._index.under_source_root(parts, source_path, skip_packages=True)

    def _reference(self, module: PythonModule, node: ast.AST, scope: Scope, seen: _Seen) -> Symbol | None:
        names = dotted_name(node)
        if not names:
            return None
        return self._bound(module, scope.lookup(names[0]), names, seen)

    def _bound(
        self, module: PythonModule, binding: Binding | None, names: tuple[str, ...], seen: _Seen
    ) -> Symbol | None:
        if binding is None:
            return self._star_imported(module, names, seen)
        if binding.kind == "import":
            return self._imported(module, binding, names[1:], seen)
        if binding.kind == "definition":
            return self._defined(module, (*binding.path, *names[1:]), len(binding.path), seen)
        if binding.kind == "receiver" and len(names) == 2:
            return self._member(module, binding.path, names[1], seen)
        return None

    def _defined(
        self, module: PythonModule, path: tuple[str, ...], definition_length: int, seen: _Seen
    ) -> Symbol | None:
        if len(path) == definition_length:
            return single(self._symbols.in_file(module.path, ".".join(path)))
        return self._member(module, path[:-1], path[-1], seen)

    def _member(self, module: PythonModule, owner: tuple[str, ...], name: str, seen: _Seen) -> Symbol | None:
        key = (module.path, (*owner, name))
        if owner not in module.classes or key in seen:
            return None
        bases, body = module.classes[owner]
        if body.owns(name):
            is_definition = body.lookup(name) == Binding("definition", (*owner, name))
            return single(self._symbols.in_file(module.path, ".".join((*owner, name)))) if is_definition else None
        for base in bases:
            base_symbol = self._reference(module, base, body.parent or body, seen | {key})
            if base_symbol is None or base_symbol["kind"] != "class":
                return None
            base_path = tuple(base_symbol["qualified_name"].split("."))
            inherited = self._member(self._module(base_symbol["path"]), base_path, name, seen | {key})
            if inherited:
                return inherited
        return None

    def _imported(
        self, module: PythonModule, binding: Binding, attributes: tuple[str, ...], seen: _Seen
    ) -> Symbol | None:
        names = (*binding.path, *attributes)
        for length in range(len(names) - 1, binding.module_length - 1, -1):
            path = self._module_file(binding, names[:length], module.path)
            if path:
                return self._exported(path, names[length:], seen)
        return None

    def _exported(self, path: str, names: tuple[str, ...], seen: _Seen) -> Symbol | None:
        key = (path, ("", *names))
        if key in seen:
            return None
        module = self._module(path)
        return self._bound(module, module.scope.lookup(names[0]), names, seen | {key})

    def _star_imported(self, module: PythonModule, names: tuple[str, ...], seen: _Seen) -> Symbol | None:
        if names[0].startswith("_"):
            return None
        found: dict[str, Symbol] = {}
        for star in module.stars:
            path = self._module_file(star, star.path, module.path)
            if not path:
                return None
            symbol = self._exported(path, names, seen)
            if symbol:
                found[symbol["id"]] = symbol
        return single(found.values())

    def _has_unknown_receiver(self, module: PythonModule, func: ast.Attribute, scope: Scope) -> bool:
        names = dotted_name(func)
        if not names:
            receiver = func.value
            return not (isinstance(receiver, ast.Call) and dotted_name(receiver.func) == ("super",))
        binding = scope.lookup(names[0])
        if binding is None or binding.kind == "definition":
            return False
        if binding.kind == "receiver":
            return len(names) > 2
        if binding.kind == "import":
            path = self._module_file(binding, binding.path[:-1], module.path)
            return bool(path) and self._module(path).scope.lookup(binding.path[-1]) == VALUE
        return True

    def _visible_method(self, module: PythonModule, name: str) -> Symbol | None:
        if name in _BUILTIN_METHODS:
            return None
        method = single(self._symbols.methods_named(name, "python"))
        return method if method and method["path"] in self._visible_paths(module) else None

    def _visible_paths(self, module: PythonModule) -> set[str]:
        if module.path not in self._visible:
            paths = {module.path}
            for binding in module.imports:
                paths.add(self._module_file(binding, binding.path, module.path))
                paths.add(self._module_file(binding, binding.path[: binding.module_length], module.path))
                symbol = self._imported(module, binding, (), frozenset())
                if symbol:
                    paths.add(symbol["path"])
            self._visible[module.path] = paths
        return self._visible[module.path]


__all__ = ["PythonCallResolver"]
