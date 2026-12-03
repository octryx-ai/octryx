"""Python module names and import resolution across the mapped files: packages, src layouts and relative imports,
with re-exports followed; what the files do not define stays unresolved."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, NamedTuple

from ..schema import symbol_id

MAX_REEXPORTS = 8
INIT = "__init__.py"


# The outermost folder with an __init__.py sets the source root (the folder above it); a folder without one below it
# is a namespace portion of that package. With no package folder above it, a file's own folder is its source root.
def module_names(paths: list[str], root_name: str) -> dict[str, str]:
    packages = {str(PurePosixPath(path).parent) for path in paths if PurePosixPath(path).name == INIT}
    found: dict[str, str] = {}
    for path in paths:
        pure = PurePosixPath(path)
        folders = [str(folder) for folder in pure.parents]
        top = max((index for index, folder in enumerate(folders) if folder in packages), default=-1)
        named = [PurePosixPath(folder).name or root_name for folder in reversed(folders[:top + 1])]
        parts = [*named, *([] if pure.name == INIT else [pure.stem])]
        if parts:
            found[path] = ".".join(parts)
    return found


# An outer package's folder is often the one on sys.path (``backend/app`` imported as ``app``). The code says which:
# a package directly inside the outermost package whose name heads an absolute import in the mapped files is also
# importable by that name. Deeper folders and plain modules are not, so ``types`` or ``mcp`` from outside the
# repository never match a nested file of that name; a name a mapped module already has keeps its meaning.
def import_roots(module_of: dict[str, str], imports: dict[str, list[dict[str, Any]]]) -> dict[str, list[str]]:
    heads = {record["module"].split(".")[0] for records in imports.values() for record in records
             if not record["level"] and record["module"]}
    known = set(module_of.values())
    packages = {name for path, name in module_of.items() if PurePosixPath(path).name == INIT}
    found: dict[str, list[str]] = {}
    for path, name in sorted(module_of.items()):
        parts = name.split(".")
        alias = ".".join(parts[1:])
        if len(parts) > 1 and parts[1] in heads and ".".join(parts[:2]) in packages and alias not in known:
            found.setdefault(alias, []).append(path)
    return found


class Target(NamedTuple):
    path: str
    qual: str
    candidates: tuple[str, ...] = ()


class Resolver:
    def __init__(self, module_of: dict[str, str], symbols: set[str], imports: dict[str, list[dict[str, Any]]],
                 defs: dict[str, dict[str, str]], variables: dict[str, set[str]]) -> None:
        self.module_of, self.symbols, self.defs, self.variables = module_of, symbols, defs, variables
        self.modules: dict[str, list[str]] = {}
        for path, name in sorted(module_of.items()):
            self.modules.setdefault(name, []).append(path)
        for alias, paths in import_roots(module_of, imports).items():
            self.modules.setdefault(alias, paths)
        self.bindings = {path: self._bindings(path, records) for path, records in imports.items()}

    def absolute(self, path: str, record: dict[str, Any]) -> str | None:
        if not record["level"]:
            return record["module"]
        own = self.module_of.get(path)
        if own is None:
            return None
        package = own if path.rpartition("/")[2] == INIT else own.rpartition(".")[0]
        parts = package.split(".") if package else []
        base = parts[:len(parts) - (record["level"] - 1)] if record["level"] - 1 < len(parts) else []
        if not base:
            return None
        return ".".join([*base, record["module"]] if record["module"] else base)

    def _bindings(self, path: str, records: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
        scopes: dict[str, dict[str, str]] = {}
        for record in sorted(records, key=lambda item: (item["line"], item["text"])):
            base = self.absolute(path, record)
            if record["name"] == "*":
                continue
            if base is None:
                # Bound to nothing the map can name: such a name is never matched by name instead.
                name, target = record["alias"] or record["name"] or record["module"].split(".")[0], ""
            elif record["name"] is None:
                name = record["alias"] or base.split(".")[0]
                target = base if record["alias"] else name
            else:
                name, target = record["alias"] or record["name"], f"{base}.{record['name']}"
            scopes.setdefault(record["scope"], {})[name] = target
        return scopes

    def lookup(self, path: str, scope: str, name: str) -> str | None:
        scopes = self.bindings.get(path, {})
        found = scopes.get(scope, {}).get(name) if scope else None
        return found if found is not None else scopes.get("", {}).get(name)

    def bound(self, path: str, scope: str, name: str) -> bool:
        return self.lookup(path, scope, name) is not None or name in self.defs.get(path, {})

    def resolve(self, dotted: str, depth: int = 0) -> Target | None:
        parts = dotted.split(".")
        cut = next((cut for cut in range(len(parts), 0, -1) if ".".join(parts[:cut]) in self.modules), 0)
        if not cut:
            return None
        paths = self.modules[".".join(parts[:cut])]
        path, rest = paths[0], parts[cut:]
        if len(paths) > 1:
            return Target("", ".".join(rest), tuple(paths))
        if not rest or rest[0] in self.defs.get(path, {}) or rest[0] in self.variables.get(path, set()):
            return Target(path, ".".join(rest))
        reexported = self.bindings.get(path, {}).get("", {}).get(rest[0])
        if reexported is None or depth >= MAX_REEXPORTS:
            return None
        # A name re-exported from outside the repository still belongs to the re-exporting module.
        followed = self.resolve(".".join([reexported, *rest[1:]]), depth + 1) if reexported else None
        return followed or Target(path, ".".join(rest))

    def chain(self, path: str, scope: str, parts: list[str]) -> Target | None:
        scopes = self.bindings.get(path, {})
        target = scopes.get(scope, {}).get(parts[0]) if scope else None
        if target is None and parts[0] in self.defs.get(path, {}):
            return Target(path, ".".join(parts))
        target = target if target is not None else scopes.get("", {}).get(parts[0])
        return self.resolve(".".join([target, *parts[1:]])) if target else None

    def symbol(self, target: Target | None) -> str | None:
        if target is None or target.candidates or not target.qual:
            return None
        found = symbol_id(target.path, target.qual)
        return found if found in self.symbols else None

    def resolve_import(self, path: str, record: dict[str, Any]) -> dict[str, Any]:
        base = self.absolute(path, record)
        if base is None:
            return {"resolution": "unresolved", "reason": "beyond_root", "target": None, "symbol": None}
        name = record["name"]
        whole = name is None or name == "*"
        target = self.resolve(base if whole else f"{base}.{name}")
        if target is None:
            return {"resolution": "unresolved", "reason": "not_in_repo", "target": None, "symbol": None}
        if target.candidates:
            return {"resolution": "unresolved", "reason": "ambiguous_module", "target": None, "symbol": None,
                    "candidates": list(target.candidates)}
        if whole and target.qual:
            return {"resolution": "unresolved", "reason": "not_a_module", "target": None, "symbol": None}
        return {"resolution": "resolved", "target": target.path, "symbol": self.symbol(target)}


__all__ = ["Resolver", "Target", "import_roots", "module_names"]
