"""The supported modules of an SDK are the ones its README lists; their ``__all__`` names what a host may import."""

import ast
import re
from pathlib import Path

HEADING = "## Public modules"
_ENTRY = re.compile(r"^- `(octryx_[a-z_.]+)`", re.MULTILINE)


def supported_modules(package: Path) -> set[str]:
    _, _, section = (package / "README.md").read_text(encoding="utf-8").partition(f"\n{HEADING}\n")
    return set(_ENTRY.findall(section.partition("\n## ")[0]))


def _source(package: Path, module: str) -> Path:
    path = package / "src" / Path(*module.split("."))
    return path / "__init__.py" if path.is_dir() else path.with_suffix(".py")


def exported_names(package: Path, module: str) -> set[str] | None:
    path = _source(package, module)
    if not path.is_file():
        return None
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(target, "id", "") == "__all__" for target in node.targets):
            return set(ast.literal_eval(node.value))
    return None


def sdk_surface(packages: set[Path]) -> dict[str, set[str] | None]:
    return {module: exported_names(package, module) for package in packages for module in supported_modules(package)}


def _imported(node: ast.AST) -> list[tuple[str, str | None]]:
    if isinstance(node, ast.Import):
        return [(alias.name, None) for alias in node.names]
    if isinstance(node, ast.ImportFrom) and not node.level:
        return [(node.module or "", alias.name) for alias in node.names]
    return []


def unsupported_imports(source: str, roots: set[str], surface: dict[str, set[str] | None]) -> list[str]:
    problems = []
    for node in ast.walk(ast.parse(source)):
        for module, name in _imported(node):
            if module.partition(".")[0] not in roots or name and f"{module}.{name}" in surface:
                continue
            if module not in surface or name and name not in (surface[module] or ()):
                problems.append(f"{node.lineno}: {module}{f'.{name}' if name else ''}")
    return problems
