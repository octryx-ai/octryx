"""Build independent provider wheels from the bundled Octryx adapters."""

import argparse
import ast
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "connector_packs"


def build(key: str, output: Path, offline: bool):
    if not key.isidentifier() or not (ROOT / key / "__init__.py").is_file():
        raise ValueError("Unknown provider")
    module = f"octryx_provider_{key}"
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp)
        target = source / module
        target.mkdir()
        for path in (ROOT / key).rglob("*.py"):
            # Absolute self-references in a bundled manifest must point at the installed wheel.
            text = path.read_text().replace(f"app.connector_packs.{key}.", f"{module}.")
            destination = target / path.relative_to(ROOT / key)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(text)
        for name in ("LICENSE", "NOTICE"):
            (source / name).write_bytes((ROOT.parents[1] / "connector-sdk" / name).read_bytes())
        (source / "pyproject.toml").write_text(f'''[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "{module.replace("_", "-")}"
version = "0.1.0a1"
license = "Apache-2.0"
requires-python = ">=3.12"
dependencies = ["octryx-connectors>=0.1.0a1,<1"]

[project.entry-points."octryx.providers"]
{key} = "{module}:PROVIDER"

[tool.setuptools.packages.find]
include = ["{module}", "{module}.*"]
namespaces = true
''')
        command = [sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir", str(output.resolve()), str(source)]
        if offline:
            command.extend(["--no-index", "--no-build-isolation"])
        subprocess.run(command, check=True)


def dependencies(key: str) -> tuple[str, ...]:
    manifest = ROOT / key / "__init__.py"
    if not key.isidentifier() or not manifest.is_file():
        raise ValueError("Unknown provider")
    for field in ast.walk(ast.parse(manifest.read_text(encoding="utf-8"))):
        if isinstance(field, ast.keyword) and field.arg == "requires_any":
            return tuple(ast.literal_eval(field.value))
    return ()


def check_selection(keys: list[str]) -> None:
    selected = set(keys)
    for key in keys:
        alternatives = dependencies(key)
        if alternatives and not selected.intersection(alternatives):
            raise ValueError(f"{key} requires one of {', '.join(alternatives)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    requested = [key.strip() for group in args.keys for key in group.split(",")]
    keys = (
        sorted(p.name for p in ROOT.iterdir() if (p / "__init__.py").is_file()) if requested == ["all"] else requested
    )
    check_selection(keys)
    for key in keys:
        build(key, args.out_dir, args.offline)


if __name__ == "__main__":
    main()
