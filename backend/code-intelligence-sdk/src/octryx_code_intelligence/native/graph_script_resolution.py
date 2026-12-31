"""TypeScript and JavaScript call targets proven by file definitions, imports and re-exports."""

from __future__ import annotations

import posixpath
import re
from collections import Counter
from typing import Any

from .graph_primitives import mask_source
from .graph_symbol_table import ModuleIndex, RepositorySymbols, Symbol, single

_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
_NAME = r"[A-Za-z_$][\w$]*"
_IMPORT = re.compile(r"^[ \t]*import\s+(?:type\s+)?([^'\";]+?)\s*\bfrom\s*['\"]([^'\"]+)['\"]", re.MULTILINE)
_REQUIRE = re.compile(
    rf"^[ \t]*(?:const|let|var)\s+(\{{[^}}]*\}}|{_NAME})\s*=\s*require\(\s*['\"]([^'\"]+)['\"]\s*\)(?!\s*[.(\[])",
    re.MULTILINE,
)
_EXPORT_LIST = re.compile(r"\bexport\s+(?:type\s+)?\{([^}]*)\}(?:\s*from\s*['\"]([^'\"]+)['\"])?")
_EXPORT_STAR = re.compile(r"\bexport\s+\*\s*from\s*['\"]([^'\"]+)['\"]")
_EXPORT_DEFAULT = re.compile(
    rf"\bexport\s+default\s+(?:(?:(?:async\s+)?function\s*\*?\s*|(?:abstract\s+)?class\s+)({_NAME})"
    rf"|({_NAME})[ \t]*(?:;|$))",
    re.MULTILINE,
)
_DECLARATION = re.compile(rf"\b(?:const|let|var|class|function\s*\*?)\s*(?<![\w$])({_NAME})")
_DESTRUCTURED = re.compile(r"\b(?:const|let|var)\s*[\[{]([^\]}=]*)[\]}]\s*=")
_Seen = frozenset[tuple[str, str]]


def _aliases(items: str, separator: str) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for item in items.split(","):
        names = re.sub(r"^\s*type\s+(?!as\b)", "", item).split(separator)
        if names[0].strip():
            aliases[names[-1].strip()] = names[0].strip()
    return aliases


class _ScriptFile:
    def __init__(self, text: str) -> None:
        source = mask_source(text, strings=False)
        self.imports: dict[str, tuple[str, str]] = {}
        self.exports: dict[str, tuple[str, str]] = {}
        for clause, module in _IMPORT.findall(source):
            self._add_import(clause, module)
        for clause, module in _REQUIRE.findall(source):
            if clause.startswith("{"):
                self._add_names(_aliases(clause.strip("{}"), ":"), module)
            else:
                self.imports[clause] = (module, "*")
        for names, module in _EXPORT_LIST.findall(source):
            for exported, local in _aliases(names, " as ").items():
                self.exports[exported] = (local, module)
        for declared, referenced in _EXPORT_DEFAULT.findall(source):
            self.exports["default"] = (declared or referenced, "")
        self.stars = _EXPORT_STAR.findall(source)
        declarations = mask_source(_REQUIRE.sub("", source))
        self.declared = Counter(_DECLARATION.findall(declarations))
        for names in _DESTRUCTURED.findall(declarations):
            self.declared.update(re.findall(_NAME, names))

    def _add_import(self, clause: str, module: str) -> None:
        named = re.search(r"\{([^}]*)\}", clause)
        if named:
            self._add_names(_aliases(named.group(1), " as "), module)
        for part in re.sub(r"\{[^}]*\}", "", clause).split(","):
            name = part.split()[-1] if part.strip() else ""
            if name:
                self.imports[name] = (module, "*" if part.strip().startswith("*") else "default")

    def _add_names(self, aliases: dict[str, str], module: str) -> None:
        for local, exported in aliases.items():
            self.imports[local] = (module, exported)


class ScriptCallResolver:
    def __init__(self, symbols: RepositorySymbols) -> None:
        self._symbols = symbols
        self._index = ModuleIndex(symbols.file_texts, suffixes=_SUFFIXES, package_file="index")
        self._files: dict[str, _ScriptFile] = {}

    def resolve(self, call: dict[str, Any], path: str) -> tuple[Symbol | None, bool]:
        receiver = call["receiver"]
        if receiver is None or call["shadowed"]:
            return None, False
        if not receiver:
            symbol = self._local(path, call["target"], frozenset())
        else:
            symbol = self._namespaced(path, receiver, call["target"])
        return symbol, bool(symbol)

    def _file(self, path: str) -> _ScriptFile:
        if path not in self._files:
            self._files[path] = _ScriptFile(self._symbols.file_texts.get(path, ""))
        return self._files[path]

    def _module_file(self, specifier: str, source_path: str) -> str:
        module = self._index.strip_suffix(specifier)
        if module.startswith(("@/", "~/")):
            return self._index.under_source_root(tuple(module[2:].split("/")), source_path)
        if not module.startswith("."):
            return ""
        parts = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), module)).split("/")
        return self._index.exact(tuple(parts[:-1] if parts[-1] == "index" else parts))

    def _namespaced(self, path: str, receiver: tuple[str, ...], name: str) -> Symbol | None:
        file = self._file(path)
        module, exported = file.imports.get(receiver[0], ("", ""))
        if len(receiver) != 1 or exported != "*" or file.declared[receiver[0]]:
            return None
        target = self._module_file(module, path)
        return self._exported(target, name, frozenset()) if target else None

    def _local(self, path: str, name: str, seen: _Seen) -> Symbol | None:
        file = self._file(path)
        if name not in file.imports:
            return single(self._symbols.in_file(path, name)) if file.declared[name] == 1 else None
        module, exported = file.imports[name]
        target = self._module_file(module, path)
        if not target or exported == "*" or file.declared[name]:
            return None
        return self._exported(target, exported, seen)

    def _exported(self, path: str, name: str, seen: _Seen) -> Symbol | None:
        if (path, name) in seen:
            return None
        seen = seen | {(path, name)}
        file = self._file(path)
        if name in file.exports:
            local, module = file.exports[name]
            if not module:
                return self._local(path, local, seen)
            target = self._module_file(module, path)
            return self._exported(target, local, seen) if target else None
        if name == "default":
            return None
        if file.declared[name]:
            return self._local(path, name, seen)
        return self._star_exported(path, file.stars, name, seen)

    def _star_exported(self, path: str, stars: list[str], name: str, seen: _Seen) -> Symbol | None:
        found: dict[str, Symbol] = {}
        for star in stars:
            target = self._module_file(star, path)
            if not target:
                return None
            symbol = self._exported(target, name, seen)
            if symbol:
                found[symbol["id"]] = symbol
        return single(found.values())


__all__ = ["ScriptCallResolver"]
