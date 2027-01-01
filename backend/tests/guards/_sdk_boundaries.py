"""Check the standalone Python package boundary independently of the host's installed dependencies."""

import ast
import re
import sys
import tomllib
from pathlib import Path

from tests.guards._name_resolution import ResolvedNames, absolute_target, argument, literal_text


def local_sdks(backend: Path) -> set[Path]:
    config = tomllib.loads((backend / "pyproject.toml").read_text())
    sources = config["tool"]["uv"]["sources"]
    pins = set(config["project"]["dependencies"])
    result = set()
    for name, source in sources.items():
        if not isinstance(source, dict) or not source.get("path", "").endswith("-sdk"):
            continue
        package = backend / source["path"]
        project = tomllib.loads((package / "pyproject.toml").read_text())["project"]
        assert project["name"] == name
        pin = f"{name}=={project['version']}"
        if name == "octryx-office":
            assert pin in config["project"]["optional-dependencies"]["office"]
            assert not any(item.startswith(name) for item in pins)
        else:
            assert pin in pins
        result.add(package)
    return result


def _imports(tree: ast.Module):
    names = ResolvedNames(tree, lambda level, name: "." * level + (name or ""))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from ((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.lineno, "." * node.level + (node.module or "")
        elif isinstance(node, ast.Call) and names.loader(node) == "import_module":
            if target := absolute_target(node, lambda level, name: "." * level + (name or "")):
                yield node.lineno, target
        elif isinstance(node, ast.Call) and names.loader(node) == "__import__":
            target, level = literal_text(argument(node, 0, "name")), argument(node, 4, "level")
            depth = level.value if isinstance(level, ast.Constant) and type(level.value) is int else 0
            if target is not None:
                yield node.lineno, "." * depth + target


def check_sdk(package: Path) -> list[str]:
    project = tomllib.loads((package / "pyproject.toml").read_text())["project"]
    name = project["name"].replace("-", "_")
    root = package / "src" / name
    extras = {
        re.split(r"[^a-zA-Z0-9_.-]", requirement)[0].replace("-", "_")
        for requirements in project.get("optional-dependencies", {}).values()
        for requirement in requirements
    }
    allowed_roots = sys.stdlib_module_names | {name} | extras
    problems = []
    # Only the optional document engine can load the five reviewed format libraries.
    approved = {}
    if name == "octryx_office":
        approved = {"python-docx": "docx", "python-pptx": "pptx", "pillow": "PIL", "openpyxl": "openpyxl", "lxml": "lxml"}
    declared = {re.split(r"[^a-zA-Z0-9_.-]", dep)[0] for dep in project.get("dependencies", [])}
    if declared != set(approved) or project.get("dynamic"):
        problems.append(f"{name}: review changes to the SDK dependency contract")
    allowed_roots |= {approved[dep] for dep in declared if dep in approved}
    if not (root / "__init__.py").is_file():
        problems.append(f"{name}: missing package")
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root)
        for line, target in _imports(ast.parse(path.read_text())):
            level = len(target) - len(target.lstrip("."))
            if level:
                allowed = level <= len(relative.parts)
            else:
                prefix = target.partition(".")[0]
                allowed = prefix in allowed_roots and prefix != "app"
                if prefix.startswith("octryx_") and prefix != name:
                    allowed = False
            if not allowed:
                problems.append(f"{name}/{relative}:{line} imports {target}")
    return problems
