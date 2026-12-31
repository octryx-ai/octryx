"""Private modules and symbols that another package, a tools subpackage or the host reaches into."""

from __future__ import annotations

import ast
from collections.abc import Iterator

from tests.guards._import_cycles import package_of
from tests.guards._import_graph import (
    LITERAL_IMPORT_CALLS,
    ModuleIndex,
    literal_import_targets,
    resolve_relative,
    resolved_names,
)
from tests.guards._name_resolution import is_private

SDK_PREFIX = "octryx_"
_TOOLS = "app.tools"
_TOOL_REGISTRY = "app.tools.registry_impl"


def _tools_owner(index: ModuleIndex, module: str) -> str:
    owner = ".".join(module.split(".")[:3])
    return _TOOLS if owner == module and module not in index.packages else owner


def _tools_private(index: ModuleIndex, module: str, target: str) -> bool:
    if not (module.startswith(_TOOLS + ".") and target.startswith(_TOOLS + ".")):
        return False
    # A target is a module or a name in one; its owner is that of the module.
    owner = _tools_owner(index, target if target in index.trees else target.rpartition(".")[0])
    # The public module <name> is the front of its own <name>_impl package.
    if owner in {_tools_owner(index, module), f"{module}_impl"}:
        return False
    pieces = target.split(".")[2:]
    # The registry builds every tool, so it may load the modules that define them, but not their private names.
    if module.startswith(_TOOL_REGISTRY + ".") and target in index.trees:
        return False
    return any(is_private(piece) for piece in pieces)


def _references(index: ModuleIndex, module: str) -> Iterator[tuple[str, str | None]]:
    names = resolved_names(index, module)
    for node in ast.walk(index.trees[module]):
        if isinstance(node, ast.Import):
            yield from ((alias.name, None) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_relative(index, module, node.level, node.module) if node.level else node.module or ""
            yield from ((base, alias.name) for alias in node.names)
        elif isinstance(node, ast.Call) and names.loader(node) in LITERAL_IMPORT_CALLS:
            yield from ((target, None) for target in literal_import_targets(index, module, node) or ())
    yield from names.private_attributes()


def private_references(index: ModuleIndex, module: str) -> set[str]:
    found = set()
    for base, name in _references(index, module):
        target = f"{base}.{name}" if name else base
        if base.startswith(SDK_PREFIX):
            if any(is_private(piece) for piece in target.split(".")):
                found.add(target)
        elif base not in index.trees:
            continue
        elif package_of(base) != package_of(module):
            if name and is_private(name):
                found.add(target)
        else:
            # A public name from a private module is recorded once, as the module.
            if name and not is_private(name) and target not in index.trees:
                target = base
            if _tools_private(index, module, target):
                found.add(target)
    return {f"private {module} -> {target}" for target in found}
