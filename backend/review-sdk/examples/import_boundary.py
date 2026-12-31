"""Example check: report newly added Python imports that cross a module boundary.

With the SDK installed, run from ``review-sdk`` (compares both revisions directly, without network access):

    python -I examples/import_boundary.py BASE TARGET --repo . \
        --path src/shop/domain --forbid shop.infra --allow shop.infra.api --source-root src

Exit codes: 0 pass, 1 changes, 2 incomplete, 3 usage or git error. The report is JSON on stdout.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from typing import NoReturn

from octryx_review.engine import CheckResult, Issue, ReviewRequest, added_lines, review

__all__ = ["GitRepository", "ImportBoundaryCheck", "main"]

type _Package = tuple[str, ...] | None
EXIT_CODES = {"pass": 0, "changes": 1, "incomplete": 2, "usage": 3}
DYNAMIC_IMPORTS = {"import_module", "__import__"}
# Code that can import without a statically readable target; any reference to it is a coverage gap.
OPAQUE_LOADERS = {"run_module", "run_path", "resolve_name", "exec_module", "load_module"}


@dataclass(frozen=True)
class _Import:
    """One imported name; ``name`` is None when it cannot be resolved statically."""

    name: str | None
    lines: tuple[int, ...]
    statement: int
    label: str
    star: bool = False
    dynamic: bool = False


def _within(name: str, parent: str, separator: str) -> bool:
    return name == parent or name.startswith(parent + separator)


def _in_paths(path: str, roots: Iterable[str]) -> bool:
    return any(root == "." or _within(path, root, "/") for root in roots)


def _from_base(node: ast.ImportFrom, package: _Package) -> str | None:
    if package is None or not 0 < node.level <= len(package):
        return None if node.level else node.module
    parent = package[: len(package) - node.level + 1]
    return ".".join((*parent, node.module) if node.module else parent)


def _span(node: ast.expr | ast.alias) -> tuple[int, ...]:
    return tuple(range(node.lineno, (node.end_lineno or node.lineno) + 1))


def _reference(node: ast.AST) -> object:
    """Return the name a node mentions; for an import alias only if it hides the original name."""
    if isinstance(node, ast.alias):
        return node.name if node.asname not in (None, node.name) else None
    if isinstance(node, ast.Constant):
        return node.value  # Covers getattr(importlib, "import_module").
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)


def _literal_target(node: ast.Call) -> str | None:
    value = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
    # Further __import__ arguments select submodules or a relative level.
    extended = _reference(node.func) == "__import__" and len(node.args) + len(node.keywords) > 1
    return value if isinstance(value, str) and not value.startswith(".") and not extended else None


def _dynamic_imports(tree: ast.AST) -> Iterator[_Import]:
    called: set[int] = set()
    for node in ast.walk(tree):  # Parents come first, so a call is seen before its function name.
        if isinstance(node, ast.Call) and _reference(node.func) in DYNAMIC_IMPORTS:
            called.add(id(node.func))
            name = _literal_target(node)
            yield _Import(name, _span(node), id(node), name or "", dynamic=True)
        elif isinstance(node, ast.expr | ast.alias) and id(node) not in called:
            opaque = _reference(node) in DYNAMIC_IMPORTS | OPAQUE_LOADERS
            if opaque or (isinstance(node, ast.Name) and node.id in {"exec", "eval"}):
                yield _Import(None, _span(node), id(node), "", dynamic=True)


def _imports(tree: ast.AST, package: _Package) -> Iterator[_Import]:
    yield from _dynamic_imports(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (_Import(alias.name, _span(alias), id(node), alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            # The module name may sit on a continuation line before the first imported name.
            header = (node.lineno, *range(node.lineno + 1, node.names[0].lineno))
            base = _from_base(node, package)
            for alias in node.names:
                star = alias.name == "*"
                name = base if star or base is None else f"{base}.{alias.name}"
                label = f"{base or '.' * node.level + (node.module or '')}.{alias.name}"
                yield _Import(name, _span(alias) + header, id(node), label, star)


def _parse(source: str | None) -> ast.Module | None:
    try:
        return None if source is None else ast.parse(source.removeprefix("\ufeff"))
    except (SyntaxError, ValueError, RecursionError):
        return None


def _activated(unchanged: list[_Import], tree: ast.AST, base: ast.AST | None, package: _Package) -> Iterator[str]:
    """Report imports on unchanged lines that the base does not prove to be old."""
    known = Counter(item.label for item in _imports(base, package)) if base else Counter()
    for item in unchanged:
        if item.dynamic and item.name is None:
            # Its target may depend on any changed line, so only identical code proves it old.
            if base is None or ast.dump(base) != ast.dump(tree):
                yield f"line {item.lines[0]}: dynamic import cannot be resolved in a changed file"
        elif known[item.label]:
            known[item.label] -= 1
        else:
            yield f"line {item.lines[0]}: unchanged line imports {item.label}, but the base does not prove it"


def _matches_diff(source: str, added: dict[int, str]) -> bool:
    text = source.replace("\r\n", "\n")
    lines = dict(enumerate(text.split("\n"), 1))
    # Python and git would number lines differently after a lone carriage return.
    return "\r" not in text and all(lines.get(number) == line.rstrip("\r") for number, line in added.items())


@dataclass(frozen=True)
class ImportBoundaryCheck:
    """Forbid imports of ``forbidden`` packages in files below ``paths``.

    ``read_source(revision, path)`` returns the full file, or None if unavailable: a hunk alone
    cannot show which statement an added line belongs to. The most specific of ``forbidden`` and
    ``allowed`` wins. ``source_roots`` are the import roots needed to resolve relative imports.
    """

    paths: tuple[str, ...]
    forbidden: tuple[str, ...]
    read_source: Callable[[str, str], str | None]
    allowed: tuple[str, ...] = ()
    source_roots: tuple[str, ...] = ()
    severity: str = "high"
    key: str = "import-boundary"

    def __post_init__(self) -> None:
        if not self.paths or not self.forbidden:
            raise ValueError("at least one path and one forbidden package are required")
        for name in (*self.forbidden, *self.allowed):
            if not all(part.isidentifier() for part in name.split(".")):
                raise ValueError(f"not a dotted module name: {name!r}")
        for path in (*self.paths, *self.source_roots):
            if path != "." and any(part in ("", ".", "..") for part in path.split("/")):
                raise ValueError(f"not a normalized repository path: {path!r}")

    def check(self, request: ReviewRequest) -> CheckResult:
        reasons = ["diff is truncated"] if request.truncated else []
        issues: list[Issue] = []
        for path, added in sorted(added_lines(request.diff).items()):
            # Deletions and renames can activate an import too, so no added line is needed.
            if path.endswith((".py", ".pyi")) and _in_paths(path, self.paths):
                found, gaps = self._check_file(path, added, request)
                issues += found
                reasons += [f"{path}: {gap}" for gap in gaps]
        return CheckResult(tuple(issues), not reasons, "; ".join(reasons))

    def _check_file(self, path: str, added: dict[int, str], request: ReviewRequest) -> tuple[list[Issue], list[str]]:
        source = self.read_source(request.target_revision, path)
        if source is None or not _matches_diff(source, added):
            return [], ["source is unavailable, not UTF-8, or does not match the diff"]
        if (tree := _parse(source)) is None:
            return [], ["source cannot be parsed"]
        package = self._package(path)
        code = {number for number, text in added.items() if text.strip() and not text.lstrip().startswith("#")}
        issues: dict[tuple[int, str], Issue] = {}
        gaps: list[str] = []
        unchanged: list[_Import] = []
        for item in _imports(tree, package):
            line = next((number for number in item.lines if number in code), None)
            rule = self._violated(item.name) if item.name else None
            gap = None if rule else self._gap(item)
            if line is None:
                unchanged += [item] if rule or gap else []
            elif rule:
                issues.setdefault((item.statement, rule), self._issue(path, line, item.name or rule, rule))
            elif gap:
                gaps.append(f"line {line}: {gap}")
        if unchanged:
            gaps += _activated(unchanged, tree, _parse(self.read_source(request.base_revision, path)), package)
        return sorted(dict.fromkeys(issues.values()), key=lambda issue: issue.line), list(dict.fromkeys(gaps))

    def _violated(self, name: str) -> str | None:
        rules = [rule for rule in (*self.forbidden, *self.allowed) if _within(name, rule, ".")]
        rule = max(rules, key=len, default=None)
        return rule if rule in self.forbidden else None

    def _gap(self, item: _Import) -> str | None:
        if item.name is None:
            return "import target cannot be resolved (dynamic, or relative without a matching source root)"
        if item.star and any(_within(rule, item.name, ".") for rule in self.forbidden):
            return f"star import from {item.name} may expose a forbidden module"
        return None

    def _package(self, path: str) -> _Package:
        roots = [root for root in self.source_roots if _in_paths(path, (root,))]
        below = [path if root == "." else path[len(root) + 1 :] for root in roots]
        return tuple(min(below, key=len).split("/")[:-1]) if below else None

    def _issue(self, path: str, line: int, name: str, rule: str) -> Issue:
        message = f"New import of {name} crosses the boundary: {rule} is forbidden here."
        fix = f"Remove the dependency on {rule} or use a module allowed for this path."
        return Issue(self.key, self.severity, path, line, message, fix)


class GitRepository:
    """Read-only access to committed content of a local repository."""

    def __init__(self, root: str) -> None:
        self._root = root

    def _output(self, *args: str) -> bytes:
        env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"}
        done = subprocess.run(["git", "-C", self._root, *args], env=env, capture_output=True, check=False)
        if done.returncode:
            raise ValueError(done.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
        return done.stdout

    def resolve(self, revision: str) -> str:
        return self._output("rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}").decode().strip()

    def diff(self, base: str, target: str) -> str:
        # Explicit flags keep user configuration from hiding or reshaping changed lines.
        flags = ("--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-relative", "--text")
        prefixes = ("--src-prefix=a/", "--dst-prefix=b/")
        output = self._output("-c", "core.quotePath=false", "diff", *flags, *prefixes, base, target, "--")
        return output.decode(errors="replace")

    def exists(self, revision: str, path: str) -> bool:
        return path == "." or bool(self._output("ls-tree", "--full-tree", revision, "--", path))

    def read_source(self, revision: str, path: str) -> str | None:
        try:
            return self._output("cat-file", "blob", f"{revision}:{path}").decode()
        except ValueError:  # Missing from this revision, or not UTF-8.
            return None


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(EXIT_CODES["usage"],f"{self.prog}: error: {message}\n")


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(description="Report newly added Python imports that cross a module boundary.")
    parser.add_argument("base")
    parser.add_argument("target")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--path", action="append", required=True, help="guarded file or directory, from the repo root")
    parser.add_argument("--forbid", action="append", required=True, help="forbidden package or module")
    parser.add_argument("--allow", action="append", default=[], help="exception below a forbidden package")
    parser.add_argument("--source-root", action="append", default=[], help="import root for relative imports")
    parser.add_argument("--severity", choices=("low", "medium", "high", "critical"), default="high")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    repository = GitRepository(args.repo)
    paths, roots = (tuple(path.rstrip("/") for path in values) for values in (args.path, args.source_root))
    try:
        check = ImportBoundaryCheck(
            paths, tuple(args.forbid), repository.read_source, tuple(args.allow), roots, args.severity
        )
        base, target = repository.resolve(args.base), repository.resolve(args.target)
        for path in (*check.paths, *check.source_roots):
            if not repository.exists(target, path) and not repository.exists(base, path):
                raise ValueError(f"path exists in neither revision: {path}")
        request = ReviewRequest(base, target, repository.diff(base, target))
        current = repository.resolve(args.target)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    report = review(request, (check,), required=(check.key,), current_revision=current)
    print(json.dumps(asdict(report), indent=2))
    return EXIT_CODES[report.status]


if __name__ == "__main__":
    sys.exit(main())
