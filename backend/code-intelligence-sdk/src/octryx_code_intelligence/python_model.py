"""Scopes, module paths and AST helpers of the Python dependency graph."""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
# A binding or resolved entity: ("symbol" | "self", Symbol), ("module", key),
# ("from", key, name) or ("other",). Module keys are slash paths without a suffix.
Binding = tuple[Any, ...]
OTHER: Binding = ("other",)


@dataclass(eq=False)
class Scope:
    kind: str
    owner_id: str
    qualname: str = ""
    parent: Scope | None = None
    symbol: Symbol | None = None
    has_star: bool = False
    bindings: dict[str, set[Binding]] = field(default_factory=dict)
    calls: list[ast.Call] = field(default_factory=list)

    def bind(self, name: str, binding: Binding = OTHER) -> None:
        self.bindings.setdefault(name, set()).add(binding)

    def only(self, name: str) -> Binding | None:
        found = self.bindings.get(name, set())
        return next(iter(found)) if len(found) == 1 else None


@dataclass(eq=False)
class Symbol:
    id: str
    scope: Scope


@dataclass(eq=False)
class Module:
    path: str
    scopes: list[Scope]
    stored_attributes: set[str] = field(default_factory=set)
    imports: list[tuple[str, str | None, int]] = field(default_factory=list)

    @property
    def is_package(self) -> bool:
        return split_path(self.path)[1] == "__init__.py"


def split_path(path: str) -> tuple[str, str]:
    directory, _, name = path.rpartition("/")
    return directory, name


def join_key(base: str, name: str) -> str:
    return f"{base}/{name}" if base else name


def own_nodes(roots: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """Yield nodes evaluated in one scope, in source order, without nested bodies.

    Lambdas and comprehensions are folded in; their names only make resolution stricter.
    """
    stack = list(roots)[::-1]
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, FUNCTION_NODES):
            args = node.args
            children: list[ast.AST | None] = [*node.decorator_list, *node.type_params]
            children += [*args.defaults, *args.kw_defaults]
            children += [*(arg.annotation for arg in argument_list(args)), node.returns]
        elif isinstance(node, ast.ClassDef):
            children = [*node.decorator_list, *node.type_params, *node.bases, *node.keywords]
        else:
            children = list(ast.iter_child_nodes(node))
        stack.extend(child for child in reversed(children) if child is not None)


def argument_list(args: ast.arguments) -> list[ast.arg]:
    extra = [arg for arg in (args.vararg, args.kwarg) if arg is not None]
    return [*args.posonlyargs, *args.args, *args.kwonlyargs, *extra]


class ModulePaths:
    """Maps import statements to provided files without touching the filesystem."""

    def __init__(self, paths: list[str]) -> None:
        self.files: dict[str, str] = {}
        self.dirs: set[str] = {""}
        # Regular packages are processed last because they win over a same-named module.
        for path in sorted(paths, key=lambda item: split_path(item)[1] == "__init__.py"):
            directory, name = split_path(path)
            self.files[directory if name == "__init__.py" else path.removesuffix(".py")] = path
            while directory:
                self.dirs.add(directory)
                directory = split_path(directory)[0]
        self.packages = {split_path(path)[0] for path in paths if split_path(path)[1] == "__init__.py"}
        self.top_packages = {key for key in self.packages if key and split_path(key)[0] not in self.packages}
        self.roots = {""} | {key for key in self.dirs if split_path(key)[1] == "src"}

    def known(self, key: str) -> bool:
        return key in self.files or key in self.dirs

    def absolute(self, dotted: str, directory: str) -> str | None:
        top, *rest = dotted.split(".")
        if top in sys.stdlib_module_names:
            return None
        roots = self.roots if directory in self.packages else self.roots | {directory}
        keys = {join_key(root, top) for root in roots} | {key for key in self.top_packages if split_path(key)[1] == top}
        found = {key for key in keys if key in self.files} or {key for key in keys if key in self.dirs}
        if len(found) != 1:
            return None
        key = "/".join([found.pop(), *rest])
        return key if self.known(key) else None

    def from_base(self, node: ast.ImportFrom, directory: str) -> str | None:
        if not node.level:
            return self.absolute(node.module or "", directory)
        parts = directory.split("/") if directory else []
        if node.level - 1 > len(parts):
            return None
        parts = parts[: len(parts) - node.level + 1] + (node.module.split(".") if node.module else [])
        key = "/".join(parts)
        return key if self.known(key) else None


def graph_node(node_id: str, path: str, name: str, node_type: str, start: int, end: int) -> dict[str, Any]:
    return {"id": node_id, "path": path, "name": name, "node_type": node_type, "line_start": start, "line_end": end}
