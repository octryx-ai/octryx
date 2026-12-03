"""`python -m octryx_claude.codemap build <checkout>` writes the canonical map of a checkout; `delta <base> <changed>`
writes the review facts between two maps. Both write to stdout or --out and exit non-zero with a message on failure."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import build_map
from .delta import delta
from .schema import dump


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m octryx_claude.codemap")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="build the code map of a checkout")
    build.add_argument("checkout")
    build.add_argument("--app-folder", default=".", help="the folder in the checkout to map")
    build.add_argument("--coverage", help="a coverage.py JSON report with per-test contexts")
    build.add_argument("--out", help="the file to write; stdout without it")
    compare = commands.add_parser("delta", help="the review facts between a base map and a changed map")
    compare.add_argument("base")
    compare.add_argument("changed")
    compare.add_argument("--changed-files", nargs="*", help="the changed paths; from file hashes without it")
    compare.add_argument("--ran", help="a file with one test id per line: the tests the pipeline ran")
    compare.add_argument("--out", help="the file to write; stdout without it")
    return parser


def _write(data: bytes, out: str | None) -> int:
    if not out:
        sys.stdout.buffer.write(data)
        return 0
    try:
        Path(out).write_bytes(data)
    except OSError as error:
        print(f"codemap: cannot write {out}: {error.strerror}", file=sys.stderr)
        return 1
    return 0


def _build(arguments: argparse.Namespace) -> int:
    root = Path(arguments.checkout) / arguments.app_folder
    if not root.is_dir():
        print(f"codemap: not a folder: {root}", file=sys.stderr)
        return 2
    if arguments.coverage and not Path(arguments.coverage).is_file():
        print(f"codemap: no coverage report at {arguments.coverage}", file=sys.stderr)
        return 2
    return _write(dump(build_map(root, coverage=arguments.coverage)), arguments.out)


def _read_map(path: str) -> dict | None:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"codemap: cannot read the map {path}: {error}", file=sys.stderr)
        return None
    if not isinstance(data, dict):
        print(f"codemap: not a map: {path}", file=sys.stderr)
        return None
    return data


def _delta(arguments: argparse.Namespace) -> int:
    base, changed = _read_map(arguments.base), _read_map(arguments.changed)
    if base is None or changed is None:
        return 2
    ran = None
    if arguments.ran:
        try:
            ran = [line.strip() for line in Path(arguments.ran).read_text(encoding="utf-8").splitlines()
                   if line.strip()]
        except OSError as error:
            print(f"codemap: cannot read the ran tests {arguments.ran}: {error.strerror}", file=sys.stderr)
            return 2
    try:
        facts = delta(base, changed, changed_files=arguments.changed_files, ran_tests=ran)
    except ValueError as error:
        print(f"codemap: {error}", file=sys.stderr)
        return 2
    return _write(dump(facts), arguments.out)


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    return _build(arguments) if arguments.command == "build" else _delta(arguments)


if __name__ == "__main__":
    sys.exit(main())
