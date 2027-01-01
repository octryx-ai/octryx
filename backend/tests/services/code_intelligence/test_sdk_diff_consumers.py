"""Host gates and review anchors read diffs through the Code Intelligence SDK."""

from datetime import datetime
from types import SimpleNamespace

import pytest

from app.services.pr_review_bot.diff_lines import ADDED, line_kind, line_text, parse_diff
from app.services.workflow_runs.octryx.declared_suite import declared_suite_result
from app.services.workflow_runs.octryx.system_tests import changed_files, docs_only, empty_tests, system_tests_result
from app.services.workflow_runs.phase_contract import previous_change
from app.services.workflow_runs.review.convergence import changed_paths
from app.services.workflow_runs.task_list import missing_proofs
from app.services.workflow_runs.teamwork.contract_gate import new_story_contracts

SYSTEM = "python -m pytest tests/system -q"


def _section(path: str, *added: str, new: bool = False) -> str:
    mode = "new file mode 100644\n" if new else ""
    hunk = f"@@ -0,0 +1,{len(added)} @@\n" + "".join(f"+{line}\n" for line in added) if added else ""
    old = "/dev/null" if new else f"a/{path}"
    return f"diff --git a/{path} b/{path}\n{mode}--- {old}\n+++ b/{path}\n{hunk}"


README = _section("README.md", "words")
QUOTED = 'diff --git "a/src/caf\\303\\251.py" "b/src/caf\\303\\251.py"\nindex 1..2 100644\n'
CODE = {
    "spaces": (_section("src/my file.py", "x = 1"), "src/my file.py"),
    "quoted": (QUOTED, "src/café.py"),
    "crlf": (_section("src/app.py", "x = 1").replace("\n", "\r\n"), "src/app.py"),
    "deleted": ("diff --git a/src/my app.py b/src/my app.py\ndeleted file mode 100644\n--- a/src/my app.py\n"
                "+++ /dev/null\n@@ -1 +0,0 @@\n-x\n", "src/my app.py"),
    "renamed to a document": ("diff --git a/src/my app.py b/docs/app.md\nsimilarity index 100%\n"
                              "rename from src/my app.py\nrename to docs/app.md\n", "docs/app.md"),
}


@pytest.mark.parametrize("name", CODE)
def test_a_mixed_change_never_skips_the_tests(name):
    patch, path = CODE[name]
    change = {"patch": README + patch}
    assert changed_files(change) == sorted(["README.md", path])
    assert docs_only(change) is False
    assert system_tests_result({"command": SYSTEM}, [], None, change=change).blocking
    edit = SimpleNamespace(tool_name="Edit", parameters={"file_path": "src/app.py"}, status="success",
                           result={"is_error": False}, created_at=datetime(2026, 1, 1))
    contract = {"phase": {"capability_class": "change"}, "preparation": {"environment": {"test": "pytest -q"}}}
    assert declared_suite_result(contract, [edit], None, change=change).blocking


def test_documents_alone_still_skip_and_unreadable_paths_do_not():
    assert docs_only({"patch": README + _section("docs/user guide.md", "x")}) is True
    unreadable = {"patch": README + "diff --git a/one b/two b/three.py\nindex 1..2\n"}
    assert (changed_files(unreadable), docs_only(unreadable)) == (None, False)


def test_review_scope_and_previous_change_name_every_path():
    patch = README + "".join(section for section, _path in CODE.values())
    assert changed_paths(patch) == ("README.md", "src/my file.py", "src/café.py", "src/app.py", "src/my app.py",
                                    "docs/app.md")
    assert previous_change(README + CODE["spaces"][0] + QUOTED)["files"] == ["README.md", "src/my file.py",
                                                                           "src/café.py"]


def test_proof_and_system_tests_are_found_in_a_path_with_spaces():
    path = "tests/system/test my page.py"
    patch = _section(path, "def test_page(page):", "    text = 'a\fdef test_fake():'", "    pass")
    assert empty_tests(SYSTEM, {"patch": patch}) == [f"{path}::test_page"]
    items = [{"id": "T1", "proof": f"{path}::test_page"}, {"id": "T2", "proof": f"{path}::test_other"}]
    assert missing_proofs(items, {"patch": patch}) == [f"T2 ({path}::test_other)"]


def test_a_changed_test_is_named_by_its_hunk_heading():
    patch = ("diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n+++ b/tests/test_a.py\n"
             "@@ -9 +9,2 @@ def test_old():\n     a = 1\n+    assert a\n")
    assert missing_proofs([{"id": "T1", "proof": "tests/test_a.py::test_old"}], {"patch": patch}) == []


def test_a_new_story_contract_with_spaces_is_read():
    new = _section("docs/stories/PAY 1.md", "# 1. Scope", "++ kept", new=True)
    assert new_story_contracts({"patch": README + new}) == "# 1. Scope\n++ kept"
    assert new_story_contracts({"patch": new + _section("docs/stories/PAY 2.md", "x")}) is None


def test_review_anchors_keep_their_lines_and_names():
    patch = ('diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\n--- "a/caf\\303\\251.py"\n'
             '+++ "b/caf\\303\\251.py"\n@@ -1 +1,2 @@\n-old\n+a\fb\n+next\n')
    files = parse_diff(patch)
    assert files["café.py"].lines == {1: ADDED, 2: ADDED}
    assert (line_text(files, "café.py", 1), line_text(files, "./café.py", 2)) == ("a\fb", "next")


def test_review_anchors_reach_hidden_folders_and_renames():
    files = parse_diff(_section(".github/my flow.yml", "on: push") + CODE["renamed to a document"][0])
    assert line_kind(files, ".github/my flow.yml", 1) == ADDED
    assert (files["docs/app.md"].status, files["docs/app.md"].old_path) == ("renamed", "src/my app.py")
