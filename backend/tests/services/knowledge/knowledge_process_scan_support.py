"""Finds references to process APIs by resolving names to their imports: ``run`` alone says nothing, an ONNX session
has one too. References count as well as calls, so ``os.system`` handed to a thread helper is found."""

from __future__ import annotations

import ast
import re

PROCESS_MODULES = frozenset({"subprocess", "multiprocessing", "pty"})
_PROCESS_API = re.compile(
    r"(?:subprocess|multiprocessing|pty)\..+"
    r"|(?:os|posix|nt)\.(?:system|popen|startfile|posix_spawnp?|fork|forkpty|(?:spawn|exec)[lv]p?e?)"
    r"|asyncio\.(?:subprocess\.)?create_subprocess_(?:exec|shell)"
    r"|concurrent\.futures\.(?:process\.)?ProcessPoolExecutor"
)
# These names mean a process on any receiver, for example ``loop.subprocess_exec`` on an event loop.
_PROCESS_ONLY_NAMES = frozenset({
    "Popen", "check_output", "check_call", "create_subprocess_exec", "create_subprocess_shell",
    "subprocess_exec", "subprocess_shell",
})
_STAR_IMPORT_MODULES = PROCESS_MODULES | {"os", "posix", "nt", "asyncio", "asyncio.subprocess", "concurrent.futures"}


def _text(node: ast.AST) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


# Scopes are merged, so a name can stand for several imports.
class ImportedNames:
    def __init__(self, tree: ast.AST) -> None:
        self._bindings: dict[str, set[str]] = {}
        nodes = list(ast.walk(tree))
        for node in nodes:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    self._bind(alias.asname or top, {alias.name if alias.asname else top})
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                for alias in node.names:
                    self._bind(alias.asname or alias.name, {f"{node.module}.{alias.name}"})
        # Two passes follow an alias of an alias; a fixed bound keeps ``path = path.parent`` finite.
        for _ in range(2):
            for node in nodes:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            self._bind(target.id, self.resolve(node.value))

    def _bind(self, name: str, meanings: set[str]) -> None:
        if meanings:
            self._bindings.setdefault(name, set()).update(meanings)

    def resolve(self, node: ast.AST) -> set[str]:
        if isinstance(node, ast.Name):
            return set(self._bindings.get(node.id, ()))
        if isinstance(node, ast.Attribute):
            return {f"{base}.{node.attr}" for base in self.resolve(node.value)}
        if isinstance(node, ast.Call) and node.args:
            if isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) > 1:
                name = _text(node.args[1])
                return {f"{base}.{name}" for base in self.resolve(node.args[0])} if name else set()
            dynamic = isinstance(node.func, ast.Name) and node.func.id == "__import__"
            if dynamic or "importlib.import_module" in self.resolve(node.func):
                module = _text(node.args[0])
                return {module} if module else set()
        return set()


def process_references(tree: ast.AST) -> list[str]:
    names = ImportedNames(tree)
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in _STAR_IMPORT_MODULES:
            found.extend(f"{node.module}.*" for alias in node.names if alias.name == "*")
        if not isinstance(node, (ast.Name, ast.Attribute, ast.Call)):
            continue
        resolved = names.resolve(node)
        matches = {path for path in resolved if _PROCESS_API.fullmatch(path)}
        if isinstance(node, ast.Call):
            matches |= resolved & PROCESS_MODULES
        if not matches and isinstance(node, ast.Attribute) and node.attr in _PROCESS_ONLY_NAMES:
            matches = {f"?.{node.attr}"}
        found.extend(matches)
    return sorted(found)
