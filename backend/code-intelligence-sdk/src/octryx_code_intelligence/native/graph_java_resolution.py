"""Java call targets proven by enclosing types, imports, packages and declared variable types."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from .graph_primitives import mask_source
from .graph_symbol_table import (
    FUNCTION_KINDS,
    TYPE_KINDS,
    RepositorySymbols,
    Symbol,
    single,
)

_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)
_IMPORT = re.compile(r"^\s*import\s+(static\s+)?([\w.]+?)(\.\*)?\s*;", re.MULTILINE)
_VARIABLE = re.compile(r"\b([A-Za-z_][\w.]*)(?:<[^;=(){}]*>)?(\[\])?\s+([A-Za-z_$][\w$]*)\s*(?=[;=,):])")
_NOT_TYPES = frozenset(
    "assert case else extends implements import instanceof new package permits return static super throw throws".split()
)
_Seen = frozenset[str]


class _JavaFile:
    def __init__(self, text: str) -> None:
        source = mask_source(text)
        package = _PACKAGE.search(source)
        self.package = package.group(1) if package else ""
        self.imports: dict[str, str] = {}
        self.static_imports: dict[str, set[str]] = defaultdict(set)
        self.wildcards: list[str] = []
        for static, name, wildcard in _IMPORT.findall(source):
            owner, _, member = name.rpartition(".")
            if static and not wildcard:
                self.static_imports[member].add(owner)
            elif wildcard and not static:
                self.wildcards.append(name)
            elif not static:
                self.imports[member] = name
        self.variable_types: dict[str, set[str]] = defaultdict(set)
        for type_name, array, name in _VARIABLE.findall(source):
            if type_name not in _NOT_TYPES:
                self.variable_types[name].add(type_name + array)


class JavaCallResolver:
    def __init__(self, symbols: RepositorySymbols) -> None:
        self._symbols = symbols
        self._files = {path: _JavaFile(text) for path, text in symbols.file_texts.items() if path.endswith(".java")}
        self._types: dict[str, list[Symbol]] = defaultdict(list)
        for symbol in symbols.by_id.values():
            if symbol["path"] in self._files and symbol["kind"] in TYPE_KINDS:
                package = self._files[symbol["path"]].package
                self._types[f"{package}.{symbol['qualified_name']}"].append(symbol)

    def resolve(self, call: dict[str, Any], path: str) -> tuple[Symbol | None, bool]:
        symbol = self._target(call, path) if path in self._files else None
        return symbol, bool(symbol)

    def _target(self, call: dict[str, Any], path: str) -> Symbol | None:
        name, receiver = call["target"], call["receiver"]
        source = self._symbols.by_id[call["source"]]
        is_type = source["kind"] in TYPE_KINDS
        enclosing = source["qualified_name"] if is_type else source["qualified_name"].rpartition(".")[0]
        if receiver is None:
            return None
        if call["constructor"]:
            return self._type(path, ".".join((*receiver, name)), enclosing)
        if not receiver:
            return self._unqualified(path, name, enclosing)
        if receiver[0] == "this":
            receiver = receiver[1:]
        if not receiver:
            owner = single(self._symbols.in_file(path, enclosing, TYPE_KINDS))
        elif len(receiver) == 1 and receiver[0] in self._files[path].variable_types:
            declared = self._files[path].variable_types[receiver[0]]
            owner = self._type(path, next(iter(declared)), enclosing) if len(declared) == 1 else None
        else:
            owner = self._type(path, ".".join(receiver), enclosing)
        return self._method(owner, name, frozenset()) if owner else None

    def _unqualified(self, path: str, name: str, enclosing: str) -> Symbol | None:
        while enclosing:
            owner = single(self._symbols.in_file(path, enclosing, TYPE_KINDS))
            symbol = self._method(owner, name, frozenset()) if owner else None
            if symbol or (owner and self._declares(owner, name)):
                return symbol
            enclosing = enclosing.rpartition(".")[0]
        owners = self._files[path].static_imports.get(name, set())
        if owners:
            owner = single(self._types.get(next(iter(owners)), [])) if len(owners) == 1 else None
            return self._method(owner, name, frozenset()) if owner else None
        return single(self._symbols.in_file(path, name, FUNCTION_KINDS))

    def _declares(self, owner: Symbol, name: str) -> bool:
        return bool(self._symbols.in_file(owner["path"], f"{owner['qualified_name']}.{name}", FUNCTION_KINDS))

    def _method(self, owner: Symbol, name: str, seen: _Seen) -> Symbol | None:
        if owner["id"] in seen:
            return None
        if self._declares(owner, name):
            return single(self._symbols.in_file(owner["path"], f"{owner['qualified_name']}.{name}", FUNCTION_KINDS))
        signature = owner["signature"]
        while re.search(r"<[^<>]*>", signature):
            signature = re.sub(r"<[^<>]*>", "", signature)
        parent = re.search(r"\bextends\s+([\w.]+)", signature)
        if owner["kind"] != "class" or not parent:
            return None
        parent_type = self._type(owner["path"], parent.group(1), owner["qualified_name"].rpartition(".")[0])
        return self._method(parent_type, name, seen | {owner["id"]}) if parent_type else None

    def _type(self, path: str, name: str, enclosing: str) -> Symbol | None:
        first, _, nested = name.partition(".")
        suffix = f".{nested}" if nested else ""
        while True:
            prefix = f"{enclosing}." if enclosing else ""
            if self._symbols.in_file(path, prefix + first, TYPE_KINDS):
                return single(self._symbols.in_file(path, prefix + name, TYPE_KINDS))
            if not enclosing:
                break
            enclosing = enclosing.rpartition(".")[0]
        file = self._files[path]
        if first in file.imports:
            return single(self._types.get(file.imports[first] + suffix, []))
        same_package = self._types.get(f"{file.package}.{name}", []) if file.package else []
        if same_package:
            return single(same_package)
        imported = [symbol for package in file.wildcards for symbol in self._types.get(f"{package}.{name}", [])]
        return single(imported or self._types.get(name, []) if nested else imported)


__all__ = ["JavaCallResolver"]
