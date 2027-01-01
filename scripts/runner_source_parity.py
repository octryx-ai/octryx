"""Compare the launcher sources and JSON data installed in a runner image with this checkout, byte for byte.

``inventory`` runs inside the image from standard input, so it may not use ``__file__``; ``compare`` runs on the host.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.machinery
import json
import os
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path

PACKAGE = "octryx_claude"
IMAGE_LIB = "opt/octryx/lib"
# Image path -> checkout path of the files docker/runner/Dockerfile copies next to the package.
COPIED_FILES = {
    "opt/split/runner.py": "docker/runner/split.py",
    "opt/octryx/entry.sh": "docker/runner/entry.sh",
}
DIRECTORY_LINK = "directory link"
IMPORTABLE = tuple(importlib.machinery.all_suffixes())
DATA_SUFFIX = ".json"
CACHE = "__pycache__"


class ParityError(Exception):
    pass


def _raise(error: OSError) -> None:
    raise error


def files_with(root: Path, suffixes: tuple[str, ...]) -> Iterator[Path]:
    # An unreadable directory must fail the check, not shorten the inventory.
    for folder, directories, files in os.walk(root, onerror=_raise):
        # compileall writes these caches; Python ignores them when the source is gone.
        directories[:] = [name for name in directories if name != CACHE]
        # os.walk does not enter linked directories, Python would.
        yield from (Path(folder, name) for name in directories if Path(folder, name).is_symlink())
        yield from (Path(folder, name) for name in files if name.endswith(suffixes))


def digest(path: Path) -> str:
    return DIRECTORY_LINK if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()


def image_inventory(image_root: Path) -> dict[str, str]:
    lib = image_root / IMAGE_LIB
    found = list(files_with(lib, IMPORTABLE)) if lib.is_dir() else []
    # Only the package: pip writes JSON of its own into the dist-info directory next to it.
    if (lib / PACKAGE).is_dir():
        found += files_with(lib / PACKAGE, (DATA_SUFFIX,))
    found += [image_root / name for name in COPIED_FILES if (image_root / name).is_file()]
    return {path.relative_to(image_root).as_posix(): digest(path) for path in found}


def _path_literal(node: ast.expr) -> Path:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _path_literal(node.left) / _path_literal(node.right)
    if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Path" and len(node.args) == 1:
        return _path_literal(node.args[0])
    return Path(ast.literal_eval(node))


def vendored_helpers(setup: Path) -> tuple[Path, tuple[str, ...]]:
    """Read which platform scripts setup.py copies into the package, without running it."""
    values = {
        target.id: node.value
        for node in ast.parse(setup.read_text(encoding="utf-8")).body if isinstance(node, ast.Assign)
        for target in node.targets if isinstance(target, ast.Name)
    }
    try:
        return _path_literal(values["VENDORED"]), tuple(ast.literal_eval(values["SCRIPTS"]))
    except (KeyError, TypeError, ValueError) as error:
        raise ParityError(f"{setup}: VENDORED and SCRIPTS must stay literal for the image check") from error


def package_data(client: Path) -> list[Path]:
    """Find the JSON files pyproject.toml declares as package data; any other declaration is an error."""
    project = client / "pyproject.toml"
    try:
        declared = tomllib.loads(project.read_text(encoding="utf-8"))["tool"]["setuptools"]["package-data"]
        found = []
        for package, patterns in declared.items():
            if package.split(".")[0] != PACKAGE or not isinstance(patterns, list):
                raise ValueError(package)
            if not all(pattern.endswith(DATA_SUFFIX) for pattern in patterns):
                raise ValueError(patterns)
            folder = client.joinpath(*package.split("."))
            found += [path for pattern in patterns for path in folder.glob(pattern)]
    except (AttributeError, KeyError, NotImplementedError, TypeError, ValueError) as error:
        raise ParityError(f"{project}: package-data must list {DATA_SUFFIX} patterns of {PACKAGE}") from error
    return [path for path in found if path.is_file() and CACHE not in path.relative_to(client).parts]


def checkout_inventory(checkout: Path) -> dict[str, str]:
    client = checkout / "clients" / "octryx-claude"
    if not (client / PACKAGE / "__init__.py").is_file():
        raise ParityError(f"no {PACKAGE} sources in {client}")
    vendored, scripts = vendored_helpers(client / "setup.py")
    sources = {
        path.relative_to(client): path
        for path in files_with(client / PACKAGE, IMPORTABLE)
        if path.suffix == ".py" and vendored not in path.relative_to(client).parents
    }
    sources.update({path.relative_to(client): path for path in package_data(client)})
    sources.update({vendored / name: checkout / "backend" / "scripts" / name for name in scripts})
    expected = {f"{IMAGE_LIB}/{name.as_posix()}": digest(path) for name, path in sources.items()}
    expected.update({name: digest(checkout / source) for name, source in COPIED_FILES.items()})
    return expected


def differences(expected: dict[str, str], installed: dict[str, str]) -> list[str]:
    found = []
    for name in sorted(expected.keys() | installed.keys()):
        if name not in installed:
            found.append(f"missing: /{name}")
        elif name not in expected:
            found.append(f"unexpected: /{name}")
        elif expected[name] != installed[name]:
            found.append(f"modified: /{name}")
    return found


def compare(checkout: Path, report: str) -> None:
    try:
        installed = json.loads(report)
    except ValueError as error:
        raise ParityError("the image returned no valid source inventory") from error
    if not isinstance(installed, dict):
        raise ParityError("the image returned no valid source inventory")
    expected = checkout_inventory(checkout)
    found = differences(expected, installed)
    if found:
        raise ParityError("\n  ".join(["the image differs from this checkout:", *found]))
    print(f"Runner sources match this checkout ({len(expected)} files)")


def main() -> None:
    parser = argparse.ArgumentParser(prog="runner_source_parity")
    parser.add_argument("command", choices=("inventory", "compare"))
    parser.add_argument("root", type=Path, help="image root for inventory, checkout for compare")
    arguments = parser.parse_args()
    if arguments.command == "inventory":
        print(json.dumps(image_inventory(arguments.root), sort_keys=True))
        return
    try:
        compare(arguments.root, sys.stdin.read())
    except (ParityError, OSError) as error:
        raise SystemExit(f"Runner source parity failed: {error}") from error


if __name__ == "__main__":
    main()
