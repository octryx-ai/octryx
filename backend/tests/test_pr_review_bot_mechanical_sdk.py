"""The PR bot and the workflow review read git through one adapter and take one SDK decision."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from octryx_review import mechanical as contract

from app.services.pr_review_bot.triage import MECHANICAL, classify
from app.services.workflow_runs.review.mechanical import GitChangeSource, mechanical_reason, verified_mechanical


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false", *args],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def staged(tmp_path: Path) -> tuple[Path, str]:
    before = {"a.py": "f(1,2)\n", "b.py": "f(1)\n", "c.ts": "let a = 1;\n", "d.yaml": "x: 1\n", "old.py": "X = 1\n",
              "run.ts": "let b = 1;\n"}
    after = {"a.py": "f(1, 2)\n", "b.py": "f(2)\n", "c.ts": "let  a = 1;\n", "d.yaml": "x: 1\r\n", "new.py": "X = 1\n"}
    _git(tmp_path, "init", "-q", "-b", "main")
    for path, text in before.items():
        (tmp_path / path).write_bytes(text.encode())
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    (tmp_path / "old.py").unlink()
    for path, text in after.items():
        (tmp_path / path).write_bytes(text.encode())
    (tmp_path / "run.ts").chmod(0o755)
    _git(tmp_path, "add", "-A")
    return tmp_path, _git(tmp_path, "rev-parse", "HEAD")


EXPECTED = {("a.py", ""): "same Python syntax tree (formatting only)",("b.py", ""): "",
            ("c.ts", ""): "whitespace only", ("d.yaml", ""): "line endings only", ("run.ts", ""): "",
            ("new.py", "old.py"): "renamed from old.py without a change"}


async def test_the_index_and_the_commit_of_it_get_the_same_reasons(staged):
    root, base = staged
    index = {(path, old): await mechanical_reason(root, base, path, old=old) for path, old in EXPECTED}
    _git(root, "commit", "-qm", "change")
    head = _git(root, "rev-parse", "HEAD")
    source = GitChangeSource(root, base, head)
    commit = {(path, old): await contract.mechanical_reason(source, path, old=old) for path, old in EXPECTED}
    assert index == commit == EXPECTED
    triaged = {(item.path, item.old): item.reason if item.kind == MECHANICAL else ""
               for item in await classify(str(root), base, head, {})}
    assert triaged == EXPECTED


async def test_an_unknown_revision_reads_as_unreadable_and_is_never_mechanical(staged):
    root, _base = staged
    source = GitChangeSource(root, "0" * 40)
    assert await source.diff("d.yaml", ignore_whitespace=False) is None
    assert await source.exact_renames("old.py", "new.py") is None
    assert await source.before("a.py") is None and await source.after("missing.py") is None
    for path, old in EXPECTED:
        assert await contract.mechanical_reason(source, path, old=old) == ""


async def test_the_workflow_and_the_bot_both_follow_the_sdk_decision(staged, monkeypatch):
    root, base = staged
    asked: list[str] = []

    async def exact_renames(self, old: str, path: str):
        asked.append(path)
        return frozenset()

    monkeypatch.setattr(GitChangeSource, "exact_renames", exact_renames)
    run = SimpleNamespace(context={"review_summarized_paths": [{"path": "new.py", "old": "old.py"}, {"path": "c.ts"}]})
    assert await verified_mechanical(run, root, base) == [("c.ts", "mechanical change (whitespace only): c.ts")]
    assert run.context["review_left_out"] == ["c.ts"]
    _git(root, "commit", "-qm", "change")
    files = {item.path: item.kind for item in await classify(str(root), base, _git(root, "rev-parse", "HEAD"), {})}
    assert files["new.py"] != MECHANICAL and files["c.ts"] == MECHANICAL
    assert asked == ["new.py", "new.py"]


async def test_changes_git_calls_whitespace_or_cannot_decode_stay_in_the_review(tmp_path):
    cases = {"sep.ts": (b'const sep = " ";\n', b'const sep = "";\n'),
             "role.ts": (b'const role = "role admin";\n', b'const role = "roleadmin";\n'),
             "quiet.py": (b"x = 1\n", b"x = 1  # nosec\n"),
             "latin.py": (b"# coding: latin-1\nx = '\xe9'\n", b"# coding: latin-1\nx = '\xe8'\n"),
             "bytes.ts": (b"// \xe9\nlet a;\n", b"// \xe9\n  let a;\n")}
    _git(tmp_path, "init", "-q")
    for index, message in enumerate(("before", "after")):
        for path, texts in cases.items():
            (tmp_path / path).write_bytes(texts[index])
        _git(tmp_path, "add", "-A")
        _git(tmp_path, "commit", "-qm", message)
    assert [item.path for item in await classify(str(tmp_path), "HEAD~1", "HEAD", {})] == sorted(cases)
    for path in cases:
        assert await mechanical_reason(tmp_path, "HEAD~1", path, head="HEAD") == "", path


async def test_rename_paths_with_tabs_and_newlines_are_not_split(tmp_path):
    _git(tmp_path, "init", "-q")
    old, new = "before\tchange.py", "after\nchange.py"
    (tmp_path / old).write_text("value = 1\n")
    _git(tmp_path, "add", "--", old)
    _git(tmp_path, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "commit", "-qm", "before")
    _git(tmp_path, "mv", "--", old, new)
    assert await GitChangeSource(tmp_path, "HEAD").exact_renames(old, new) == {(old, new)}
