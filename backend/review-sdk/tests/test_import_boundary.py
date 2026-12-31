"""Behaviour of the import boundary example, driven by real git diffs."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SDK = Path(__file__).resolve().parents[1]
SCRIPT = SDK / "examples" / "import_boundary.py"
_spec = importlib.util.spec_from_file_location("import_boundary_example", SCRIPT)
assert _spec and _spec.loader
example = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = example
_spec.loader.exec_module(example)

FILE = "src/shop/domain/order.py"
ENV = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")

    def git(self, *args: str) -> str:
        command = ["git", "-C", str(self.root), *args]
        return subprocess.run(command, env=ENV, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, files: dict[str, str | bytes | None]) -> str:
        for name, content in files.items():
            path = self.root / name
            if content is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode() if isinstance(content, str) else content)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")
        return self.git("rev-parse", "HEAD")

    def run(self, *extra: str, path: str = "src/shop/domain") -> tuple[int, dict]:
        done = self.raw("HEAD~1", "HEAD", "--path", path, "--forbid", "shop.infra", *extra)
        assert done.stdout, done.stderr
        return done.returncode, json.loads(done.stdout)

    def raw(self, *args: str) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-I", str(SCRIPT), "--repo", str(self.root), *args]
        return subprocess.run(command, env=ENV, capture_output=True, text=True)

    def change(self, before: str, after: str | bytes, *extra: str) -> tuple[int, dict]:
        self.commit({FILE: before})
        self.commit({FILE: after})
        return self.run(*extra)


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def found(report: dict) -> list[tuple[str, int]]:
    return [(issue["file"], issue["line"]) for issue in report["issues"]]


@pytest.mark.parametrize(
    ("before", "after", "line"),
    [
        ("x = 1\n", "x = 1\nimport shop.infra.db\n", 2),
        ("x = 1\n", "x = 1\nfrom shop import infra\n", 2),
        ("from shop.infra import (\n    a,\n)\n", "from shop.infra import (\n    a,\n    b,\n)\n", 3),
        ("from shop.ok import (\n    a,\n)\n", "from shop.infra import (\n    a,\n)\n", 1),
        ("from shop import (\n    ok,\n)\n", "from shop import (\n    ok,\n    infra as i,\n)\n", 3),
        ("from \\\n    shop.ok import a\n", "from \\\n    shop.infra import a\n", 2),
        ("def f():\n    pass\n", "def f():\n    import shop.infra\n", 2),
        ("x = 1\n", 'import importlib\nimportlib.import_module("shop.infra.db")\n', 2),
        ("x = 1\r\n", "x = 1\r\nimport shop.infra\r\n", 2),
        ("\ufeffx = 1\n", "\ufeffimport shop.infra\nx = 1\n", 1),
    ],
)
def test_new_forbidden_import_is_reported_on_its_added_line(repo, before, after, line):
    code, report = repo.change(before, after)
    assert (code, report["status"], found(report)) == (1, "changes", [(FILE, line)])


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("import shop.infra\n", "import shop.infra\nx = 1\n"),
        ("import shop.infra\nx = 1\n", "x = 1\n"),
        ("x = 1\n", "import shop.infrastructure\n"),
        ("x = 1\n", 'TEXT = """\nimport shop.infra\n"""\n'),
        ("from shop.infra import (\n    a,\n)\n", "from shop.infra import (\n    # why\n    a,\n)\n"),
    ],
)
def test_existing_similar_or_quoted_imports_pass(repo, before, after):
    code, report = repo.change(before, after)
    assert (code, report["status"], report["issues"]) == (0, "pass", [])


@pytest.mark.parametrize(
    "after",
    [
        "def broken(:\n",
        b"# \xff\nimport shop.infra\n",
        "from shop import *\n",
        "name = 'x'\n__import__(name)\n",
        "from ..infra import db\n",
    ],
)
def test_undecidable_input_is_incomplete(repo, after):
    code, report = repo.change("x = 1\n", after)
    assert (code, report["status"]) == (2, "incomplete")
    assert any(FILE in reason for reason in report["reasons"])


QUOTED = '"""\nimport shop.infra\n"""\n'


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (QUOTED, "import shop.infra\n"),
        (QUOTED, "x = 1\nimport shop.infra\ny = 2\n"),
        ("import shop.infra\n" + QUOTED, "import shop.infra\nimport shop.infra\n"),
        ('"""\nfrom shop import *\n"""\n', "from shop import *\n"),
        ('"""\nfrom ..infra import db\n"""\n', "from ..infra import db\n"),
        ("def broken(:\nimport shop.infra\n", "import shop.infra\n"),
        ("load = print\nload('shop.infra')\n", "load = __import__\nload('shop.infra')\n"),
        ("name = 'json'\n__import__(name)\n", "name = 'shop.infra'\n__import__(name)\n"),
    ],
)
def test_import_activated_on_an_unchanged_line_is_incomplete(repo, before, after):
    code, report = repo.change(before, after)
    assert (code, report["status"], report["issues"]) == (2, "incomplete", [])
    assert any(FILE in reason for reason in report["reasons"])


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("import shop.infra\nx = 1\ny = 2\n", "import shop.infra\ny = 2\n"),
        ("from ..infra import db\nx = 1\n", "from ..infra import db\n"),
        ("__import__(name)\n# old\n", "__import__(name)\n"),
        ('"""\nimport shop.other\n"""\n', "import shop.other\n"),
    ],
)
def test_deletions_that_activate_nothing_forbidden_pass(repo, before, after):
    code, report = repo.change(before, after)
    assert (code, report["status"], report["reasons"]) == (0, "pass", [])


@pytest.mark.parametrize(
    "after",
    [
        '__import__("shop", fromlist=["infra"])\n',
        '__import__("shop", None, None, ["infra"])\n',
        '__import__("infra", globals(), level=2)\n',
        'from importlib import import_module as im\nim("shop.infra.db")\n',
        'import importlib\nim = importlib.import_module\nim("shop.infra.db")\n',
        'import importlib\ngetattr(importlib, "import_module")("shop.infra")\n',
        'from functools import partial\npartial(__import__, "shop.infra")()\n',
        'import runpy\nrunpy.run_module("shop.infra")\n',
        'exec("import shop.infra")\n',
    ],
)
def test_untracked_dynamic_import_is_incomplete(repo, after):
    code, report = repo.change("x = 1\n", after)
    assert (code, report["status"]) == (2, "incomplete")
    assert any(FILE in reason for reason in report["reasons"])


def test_new_call_of_an_existing_import_alias_is_incomplete(repo):
    before = "from importlib import import_module as im\n"
    assert repo.change(before, before + 'im("shop.infra.db")\n')[0] == 2


def test_literal_dynamic_import_outside_the_boundary_passes(repo):
    after = 'from importlib import import_module\nimport_module("json")\n__import__("shop.other")\n'
    assert repo.change("x = 1\n", after)[0] == 0


def test_source_root_resolves_relative_imports(repo):
    code, report = repo.change("x = 1\n", "from ..infra import db\n", "--source-root", "src")
    assert (code, found(report)) == (1, [(FILE, 1)])


def test_allowed_module_is_an_exception_with_module_boundaries(repo):
    after = "from shop.infra import api\nimport shop.infra.api.v1\nimport shop.infra.api_private\n"
    code, report = repo.change("x = 1\n", after, "--allow", "shop.infra.api")
    assert (code, found(report)) == (1, [(FILE, 3)])


def test_only_configured_paths_are_checked(repo):
    repo.commit({"README": "x"})
    repo.commit({FILE: "x = 1\n", "src/shop/domain_tools/a.py": "import shop.infra\n"})
    assert repo.run()[0] == 0


def test_move_into_boundary_is_found_despite_hostile_diff_config(repo):
    for key, value in {"diff.renames": "true", "diff.noprefix": "true", "color.ui": "always"}.items():
        repo.git("config", key, value)
    source = "import shop.infra\nx = 1\n"
    repo.commit({"src/shop/app/order.py": source, ".gitattributes": "*.py -diff\n"})
    repo.commit({"src/shop/app/order.py": None, FILE: source})
    code, report = repo.run()
    assert (code, found(report)) == (1, [(FILE, 1)])


def test_bad_usage_has_its_own_exit_code(repo):
    head = repo.commit({FILE: "x = 1\n"})
    assert repo.raw(head, "missing", "--path", "src", "--forbid", "shop.infra").returncode == 3
    assert repo.raw(head, head, "--path", "typo", "--forbid", "shop.infra").returncode == 3
    assert repo.raw(head, head, "--path", "src", "--forbid", "not-a-module").returncode == 3
    assert repo.raw(head).returncode == 3


DIFF = f"diff --git a/{FILE} b/{FILE}\n--- a/{FILE}\n+++ b/{FILE}\n@@ -0,0 +1 @@\n+import shop.infra\n"


def check(diff: str, source: str | None, *, truncated: bool = False):
    boundary = example.ImportBoundaryCheck(
        paths=("src/shop/domain",),
        forbidden=("shop.infra",),
        read_source=lambda revision, path: source if revision == "target" else None,
    )
    return boundary.check(example.ReviewRequest("base", "target", diff, truncated=truncated))


@pytest.mark.parametrize("source", [None, "import shop.other\n", ""])
def test_missing_or_mismatching_source_is_incomplete(source):
    result = check(DIFF, source)
    assert not result.complete and FILE in result.reason and not result.issues


def test_truncated_diff_keeps_findings_but_is_incomplete():
    result = check(DIFF, "import shop.infra\n", truncated=True)
    assert not result.complete and [issue.line for issue in result.issues] == [1]


@pytest.mark.parametrize(
    ("name", "path"), [(FILE, FILE), ('"src/shop/domain/\\303\\274.py"', "src/shop/domain/\u00fc.py")]
)
def test_rename_into_boundary_without_content_is_incomplete(name, path):
    new = f'"b/{name[1:]}' if name.startswith('"') else f"b/{name}"
    diff = f"diff --git a/old.py {new}\nsimilarity index 100%\nrename from old.py\nrename to {name}\n"
    result = check(diff, "import shop.infra\n")
    assert not result.complete and path in result.reason


def test_binary_patch_never_passes():
    diff = f"diff --git a/{FILE} b/{FILE}\nindex 1..2 100644\nBinary files a/{FILE} and b/{FILE} differ\n"
    boundary = example.ImportBoundaryCheck(("src",), ("shop.infra",), lambda revision, path: "")
    report = example.review(example.ReviewRequest("base", "target", diff), (boundary,))
    assert report.status == "incomplete"


def test_repeated_import_on_one_line_is_one_issue(repo):
    code, report = repo.change("x = 1\n", "import shop.infra; import shop.infra\n")
    assert (code, found(report)) == (1, [(FILE, 1)])
