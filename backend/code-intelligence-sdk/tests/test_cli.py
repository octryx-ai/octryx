import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from octryx_code_intelligence import cli


class FakeSnapshot:
    """Records what the command line hands to the snapshot API."""

    calls: list = []
    status = "ready"

    def __init__(self, data):
        self.data = data

    @classmethod
    def from_files(cls, repository, revision, files):
        return cls({"repository": repository, "revision": revision, "files": files})

    @classmethod
    def from_dict(cls, data):
        if "revision" not in data:
            raise KeyError("revision")
        return cls(data)

    def as_dict(self):
        return {"revision": self.data["revision"], "paths": sorted(self.data["files"])}

    def impact(self, query=None, *, node_id=None, path=None, depth=3, max_nodes=100):
        self.calls.append(("impact", self.data, query, node_id, path, depth, max_nodes))
        return {"status": self.status}

    def changes(self, diff, *, side="base", expected_revision, depth=3, max_nodes=100):
        self.calls.append(("changes", self.data, diff, side, expected_revision))
        if expected_revision != self.data["revision"]:
            raise ValueError("snapshot revision does not match")
        return {"status": self.status}


def run(*argv):
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = cli.main([str(arg) for arg in argv])
    return code, json.loads(stdout.getvalue())


class TemporaryDirectoryTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()


class ArgumentTests(unittest.TestCase):
    def test_invalid_combinations_are_usage_errors(self):
        cases = (
            [],
            ["--repo", "."],
            ["--symbol", "run"],
            ["--repo", ".", "--symbol="],
            ["--repo", ".", "--node-id", "n1", "--path", "app.py"],
            ["--repo", ".", "--compare", "HEAD", "--path", "app.py"],
            ["--repo", ".", "--compare", "HEAD", "--symbol", "run"],
            ["--snapshot", "graph.json", "--compare", "HEAD"],
            ["--snapshot", "graph.json", "--symbol", "run", "--revision", "HEAD"],
            ["--snapshot", "graph.json", "--symbol", "run", "--repo", "."],
            ["--snapshot", "graph.json", "--symbol", "run", "--include", "*.py"],
            ["--snapshot", "graph.json", "--export", "copy.json"],
            ["--repo", ".", "--symbol", "run", "--depth", "0"],
            ["--repo", ".", "--symbol", "run", "--depth", "x"],
            ["--repo", ".", "--symbol", "run", "--max-nodes", "10001"],
        )
        for argv in cases:
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    cli.main(argv)
                self.assertEqual(raised.exception.code, 2)


@patch.object(cli, "Snapshot", FakeSnapshot)
class SnapshotFileTests(TemporaryDirectoryTestCase):
    def setUp(self):
        super().setUp()
        FakeSnapshot.calls = []
        self.file = self.root / "graph.json"

    def test_query_uses_the_snapshot_and_bounds(self):
        self.file.write_text('{"revision": "r1"}', encoding="utf-8")
        code, result = run("--snapshot", self.file, "--node-id", "n1", "--depth", 2, "--max-nodes", 7)
        self.assertEqual((code, result), (0, {"status": "ready", "input": {}}))
        self.assertEqual(FakeSnapshot.calls, [("impact", {"revision": "r1"}, None, "n1", None, 2, 7)])

    def test_path_narrows_a_symbol(self):
        self.file.write_text('{"revision": "r1"}', encoding="utf-8")
        run("--snapshot", self.file, "--symbol", "run", "--path", "app.py")
        self.assertEqual(FakeSnapshot.calls, [("impact", {"revision": "r1"}, "run", None, "app.py", 3, 100)])

    def test_unselected_node_has_its_own_exit_status(self):
        self.file.write_text('{"revision": "r1"}', encoding="utf-8")
        for status in ("needs_clarification", "node_not_found"):
            with self.subTest(status=status), patch.object(FakeSnapshot, "status", status):
                code, result = run("--snapshot", self.file, "--symbol", "run")
                self.assertEqual((code, result["status"]), (1, status))

    def test_invalid_files_are_errors_without_their_contents(self):
        for content in ("private-marker", '["private-marker"]', '{"private-marker": 1}'):
            with self.subTest(content=content):
                self.file.write_text(content, encoding="utf-8")
                code, result = run("--snapshot", self.file, "--symbol", "run")
                self.assertEqual((code, result["status"]), (2, "error"))
                self.assertNotIn("private-marker", json.dumps(result))

    def test_missing_and_oversized_files_are_errors(self):
        self.assertEqual(run("--snapshot", self.file, "--symbol", "run")[0], 2)
        self.file.write_text('{"revision": "r1"}', encoding="utf-8")
        with patch.object(cli, "MAX_SNAPSHOT_BYTES", 5):
            code, result = run("--snapshot", self.file, "--symbol", "run")
        self.assertEqual(code, 2)
        self.assertIn("exceeds", result["error"])


@unittest.skipUnless(shutil.which("git"), "git is required")
class RepositoryTestCase(TemporaryDirectoryTestCase):
    def setUp(self):
        super().setUp()
        FakeSnapshot.calls = []
        self.repo = self.root / "sample"
        self.repo.mkdir()
        self.git("init", "-q")

    def git(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false")
        done = subprocess.run(["git", *identity, *args], cwd=self.repo, env=env, check=True, capture_output=True)
        return done.stdout.decode().strip()

    def commit(self, files):
        for name, content in files.items():
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")
        return self.git("rev-parse", "HEAD")


@patch.object(cli, "Snapshot", FakeSnapshot)
class RepositoryTests(RepositoryTestCase):
    def indexed(self):
        return FakeSnapshot.calls[-1][1]["files"]

    def test_indexes_committed_source_only(self):
        source = {"app.py": "x = 1\n", "deploy/a b.yaml": "y: 1\n", "empty.py": ""}
        commit = self.commit({**source, ".env": "KEY=private-marker\n", "logo.png": b"\0"})
        (self.repo / "app.py").write_text("uncommitted\n", encoding="utf-8")
        code, result = run("--repo", self.repo, "--symbol", "x")
        self.assertEqual((code, result["status"]), (0, "ready"))
        self.assertEqual(result["input"], {"revision": commit, "files": 3, "include": [], "skipped": {}})
        self.assertEqual(self.indexed(), source)
        self.assertEqual(FakeSnapshot.calls[-1][1]["repository"], "sample")

    def test_subdirectory_still_reads_the_full_tree(self):
        self.commit({"app.py": "x = 1\n", "pkg/b.py": "y = 1\n"})
        run("--repo", self.repo / "pkg", "--symbol", "x")
        self.assertEqual(set(self.indexed()), {"app.py", "pkg/b.py"})

    def test_include_is_repeatable_and_replaces_the_default_types(self):
        self.commit({"a/one.py": "", "b/deep/two.py": "", "b/notes.txt": "", "c/three.py": "", "a/notes.txt": ""})
        run("--repo", self.repo, "--symbol", "x", "--include", "a/*", "--include", "b/*.py")
        self.assertEqual(set(self.indexed()), {"a/one.py", "a/notes.txt", "b/deep/two.py"})
        code, result = run("--repo", self.repo, "--symbol", "x", "--include", "missing/*")
        self.assertEqual((code, result["status"]), (2, "error"))

    def test_skipped_files_make_the_result_partial_and_block_export(self):
        os.symlink("app.py", self.repo / "link.py")
        self.commit({"app.py": "x = 1\n", "large.py": "#" * 50, "latin.py": b"# \xe9\n", "nul.py": b"\0"})
        target = self.root / "graph.json"
        with patch.object(cli, "MAX_FILE_BYTES", 20):
            code, result = run("--repo", self.repo, "--symbol", "x")
            export_code, export = run("--repo", self.repo, "--export", target)
        self.assertEqual((code, result["status"]), (0, "partial"))
        self.assertEqual(result["input"]["skipped"], {"not_utf8_text": 2, "symlink": 1, "too_large": 1})
        self.assertEqual((export_code, export["status"]), (2, "error"))
        self.assertFalse(target.exists())

    def test_total_bounds_reject_the_input(self):
        self.commit({"a.py": "a = 1\n", "b.py": "b = 1\n"})
        for name, value in (("MAX_FILES", 1), ("MAX_TOTAL_BYTES", 8), ("MAX_LISTING_BYTES", 10)):
            with self.subTest(bound=name), patch.object(cli, name, value):
                code, result = run("--repo", self.repo, "--symbol", "a")
                self.assertEqual((code, result["status"]), (2, "error"))
        self.assertEqual(FakeSnapshot.calls, [])

    def test_compare_diffs_from_revision_to_compare(self):
        base = self.commit({"app.py": "old = 1\n"})
        head = self.commit({"app.py": "new = 1\n"})
        code, result = run("--repo", self.repo, "--revision", "HEAD~1", "--compare", "HEAD")
        self.assertEqual(code, 0)
        self.assertEqual((result["input"]["revision"], result["input"]["compare"]), (base, head))
        _, data, diff, side, expected = FakeSnapshot.calls[-1]
        self.assertEqual((data["files"], side, expected), ({"app.py": "old = 1\n"}, "base", base))
        self.assertIn("--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-old = 1\n+new = 1\n", diff)
        self.assertNotIn("old = 1", json.dumps(result))

        run("--repo", self.repo, "--compare", "HEAD~1")
        self.assertIn("-new = 1\n+old = 1\n", FakeSnapshot.calls[-1][2])

    def test_oversized_diff_is_rejected(self):
        self.commit({"app.py": "old = 1\n"})
        self.commit({"app.py": "new = 1\n"})
        with patch.object(cli, "MAX_DIFF_BYTES", 20):
            code, result = run("--repo", self.repo, "--compare", "HEAD~1")
        self.assertEqual((code, result["status"]), (2, "error"))

    def test_snapshot_of_another_revision_is_rejected(self):
        self.commit({"app.py": "old = 1\n"})
        self.commit({"app.py": "new = 1\n"})
        file = self.root / "graph.json"
        file.write_text('{"revision": "other"}', encoding="utf-8")
        code, result = run("--snapshot", file, "--repo", self.repo, "--compare", "HEAD~1")
        self.assertEqual((code, result["error"]), (2, "snapshot revision does not match"))

    def test_bad_revisions_are_errors(self):
        self.commit({"app.py": "x = 1\n"})
        for argv in (["--revision", "missing"], ["--revision=--all"], ["--revision", "HEAD:app.py"], ["--revision="]):
            with self.subTest(argv=argv):
                code, result = run("--repo", self.repo, "--symbol", "x", *argv)
                self.assertEqual((code, result["status"]), (2, "error"))
        self.assertEqual(run("--repo", self.root / "absent", "--symbol", "x")[0], 2)

    def test_export_never_overwrites(self):
        commit = self.commit({"app.py": "x = 1\n"})
        target = self.root / "graph.json"
        code, result = run("--repo", self.repo, "--export", target)
        self.assertEqual((code, result["status"], result["export"]), (0, "ready", str(target)))
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"revision": commit, "paths": ["app.py"]})
        self.assertEqual(FakeSnapshot.calls, [])
        target.write_text("keep", encoding="utf-8")
        self.assertEqual(run("--repo", self.repo, "--export", target)[0], 2)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    @unittest.skipIf(os.name == "nt", "uses a shell script")
    def test_repository_configuration_runs_nothing(self):
        self.commit({"app.py": "old = 1\n", ".gitattributes": "*.py diff=custom filter=custom\n"})
        self.commit({"app.py": "new = 1\n"})
        marker = self.root / "executed"
        script = self.root / "run.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
        script.chmod(0o755)
        for key in ("diff.external", "diff.custom.command", "diff.custom.textconv", "filter.custom.smudge",
                    "filter.custom.clean", "core.fsmonitor", "core.pager"):  # fmt: skip
            self.git("config", key, str(script))
        with patch.dict(os.environ, {"GIT_EXTERNAL_DIFF": str(script), "GIT_DIR": str(self.root / "elsewhere")}):
            code, _ = run("--repo", self.repo, "--compare", "HEAD~1")
        self.assertEqual(code, 0)
        self.assertIn("-new = 1\n+old = 1\n", FakeSnapshot.calls[-1][2])
        self.assertFalse(marker.exists())


class RealSnapshotTests(RepositoryTestCase):
    def test_export_reports_incomplete_analysis(self):
        self.commit({"lib.py": "def broken(:\n"})
        code, result = run("--repo", self.repo, "--export", self.root / "index.json")
        self.assertEqual((code, result["status"]), (0, "partial"))
        self.assertGreater(result["warning_count"], 0)

    def test_filtered_export_reports_both_scope_and_syntax_warnings(self):
        self.commit({"lib.py": "def broken(:\n"})
        target = self.root / "subset.json"
        _, result = run("--repo", self.repo, "--include", "lib.py", "--export", target)
        saved = json.loads(target.read_text())
        self.assertGreater(len(saved["warnings"]), 1)
        self.assertEqual(result["warning_count"], len(saved["warnings"]))

    def test_export_size_is_checked_before_writing(self):
        self.commit({"lib.py": "pass\n"})
        target = self.root / "large.json"
        with patch.object(cli, "MAX_SNAPSHOT_BYTES", 8):
            self.assertEqual(run("--repo", self.repo, "--export", target)[0], 2)
        self.assertFalse(target.exists())

    def test_filtered_export_stays_partial(self):
        self.commit({"lib.py": "def f(): return 1", "api.py": "from lib import f"})
        target = self.root / "graph.json"
        self.assertEqual(run("--repo", self.repo, "--include", "lib.py", "--export", target)[0], 0)
        _, report = run("--snapshot", target, "--symbol", "f")
        self.assertEqual(report["status"], "partial")
        self.assertTrue(any("--include" in w for w in report["warnings"]))

    def test_history_uses_the_selected_revision(self):
        base = self.commit({"app.py": "def helper(): return 1\n"})
        self.commit({"app.py": "def helper(): return 2\n"})
        code, report = run("--repo", self.repo, "--revision", base, "--symbol", "helper", "--history")
        self.assertEqual(code, 0)
        (history,) = report["history"].values()
        self.assertEqual(history["commits"][0]["commit"], base)
        self.assertEqual(history["commits"][0]["basis"], "definition_line")

    def test_compare_added_symbol_on_head_and_human_output(self):
        self.commit({"base.py": "pass"})
        head = self.commit({"new.py": "def work(): pass\ndef client(): work()\n"})
        args = ["--repo", str(self.repo), "--revision", "HEAD~1", "--compare", "HEAD", "--side", "head"]
        code, report = run(*args)
        self.assertEqual(code, 0)
        self.assertEqual(report["revision"], head)
        self.assertEqual(report["changes"]["unmatched_paths"], [])
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            self.assertEqual(cli.main(["--repo", str(self.repo), "--symbol", "work", "--format", "text"]), 0)
        self.assertIn("work <-[calls @2]- client", text.getvalue())

    def test_exported_snapshot_gives_the_same_answers(self):
        self.commit({"app.py": "def helper():\n    return 1\n\n\ndef caller():\n    return helper()\n"})
        self.commit({"app.py": "def helper():\n    return 2\n\n\ndef caller():\n    return helper()\n"})
        target = self.root / "graph.json"
        self.assertEqual(run("--repo", self.repo, "--export", target)[0], 0)
        for query in (["--path", "app.py"], ["--compare", "HEAD~1"]):
            with self.subTest(query=query):
                direct_code, direct = run("--repo", self.repo, *query)
                source = ["--repo", self.repo] if query[0] == "--compare" else []
                code, exported = run("--snapshot", target, *source, *query)
                self.assertEqual((direct_code, code), (0, 0))
                del direct["input"], exported["input"]
                self.assertEqual(direct, exported)


if __name__ == "__main__":
    unittest.main()
