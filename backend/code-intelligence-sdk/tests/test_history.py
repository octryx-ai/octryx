import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from octryx_code_intelligence import history
from octryx_code_intelligence.history import history_anchors


class ReferenceTests(unittest.TestCase):
    def test_only_issue_references_are_extracted(self):
        cases = {
            "ABC-123: fix (#45), again ABC-123": ["ABC-123", "#45"],
            "Merge branch 'feature/AB2-7-short-name'": ["AB2-7"],
            "Use UTF-8 and SHA-256, see CVE-2024-1234": [],
            "abc-1 A-1 ABC-0 XABC-12345678901 &#39; repo#5 #12ab": [],
            "Port other/repo#5": ["other/repo#5"],
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(history.issue_references(message), expected)

    def test_references_are_bounded(self):
        message = " ".join(f"#{number}" for number in range(1, 100))
        self.assertEqual(len(history.issue_references(message)), history.MAX_REFERENCES)


@unittest.skipUnless(shutil.which("git"), "git is required")
class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.repo = self.root / "sample"
        self.repo.mkdir()
        self.git("init", "-q")

    def git(self, *args, day=1):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        date = f"2024-01-{day:02}T12:00:00+0000"
        env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        env |= {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        identity = ("-c", "user.name=Private Person", "-c", "user.email=private@example.invalid")
        done = subprocess.run(
            ["git", *identity, "-c", "commit.gpgsign=false", *args],
            cwd=self.repo, env=env, check=True, capture_output=True,
        )  # fmt: skip
        return done.stdout.decode().strip()

    def commit(self, message, files, day=1):
        for name, content in files.items():
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, day=day)
        return self.git("rev-parse", "HEAD")

    def three_commits(self):
        return [
            self.commit("ABC-1 private subject", {"pkg/app.py": "def one(): pass\n"}, day=1),
            self.commit("Extend\n\nRefs: #22", {"pkg/app.py": "def one(): pass\ndef two(): pass\n"}, day=2),
            self.commit("ABC-3", {"pkg/app.py": "def one(): return 1\ndef two(): pass\n"}, day=3),
        ]

    def ids(self, result):
        return [(row["commit"], row["basis"]) for row in result["commits"]]

    def assert_rejected(self, result):
        self.assertEqual(result["commits"], [])
        self.assertEqual(len(result["warnings"]), 1, result)

    def test_definition_line_comes_first_then_file_history(self):
        first, second, third = self.three_commits()
        result = history_anchors(self.repo, third, {"path": "pkg/app.py", "line_start": 2})
        self.assertEqual(
            result,
            {
                "commits": [
                    {"commit": second, "date": "2024-01-02", "references": ["#22"], "basis": "definition_line"},
                    {"commit": third, "date": "2024-01-03", "references": ["ABC-3"], "basis": "file_history"},
                    {"commit": first, "date": "2024-01-01", "references": ["ABC-1"], "basis": "file_history"},
                ],
                "warnings": [],
            },
        )

    def test_nothing_after_the_revision_is_reported(self):
        first, second, _ = self.three_commits()
        result = history_anchors(self.repo, second, {"path": "pkg/app.py", "line_start": 1})
        self.assertEqual(self.ids(result), [(first, "definition_line"), (second, "file_history")])

    def test_limit_includes_the_definition_line(self):
        first, second, third = self.three_commits()
        node = {"path": "pkg/app.py", "line_start": 2}
        self.assertEqual(self.ids(history_anchors(self.repo, third, node, limit=1)), [(second, "definition_line")])
        rows = self.ids(history_anchors(self.repo, third, {"path": "pkg/app.py"}, limit=2))
        self.assertEqual(rows, [(third, "file_history"), (second, "file_history")])

    def test_subdirectory_of_the_repository_gives_the_same_result(self):
        head = self.three_commits()[-1]
        node = {"path": "pkg/app.py", "line_start": 2}
        self.assertEqual(history_anchors(self.repo / "pkg", head, node), history_anchors(self.repo, head, node))

    def test_paths_are_literal(self):
        self.commit("ABC-1", {"ab.py": "x = 1\n"})
        head = self.commit("ABC-2", {"[ab]*.py": "x = 2\n", "-n.py": "x = 3\n"})
        self.commit("ABC-3", {"ab.py": "x = 4\n"})
        for path in ("[ab]*.py", "-n.py"):
            with self.subTest(path=path):
                result = history_anchors(self.repo, head, {"path": path, "line_start": 1})
                self.assertEqual((self.ids(result), result["warnings"]), ([(head, "definition_line")], []))

    def test_only_full_commit_ids_are_accepted(self):
        head = self.commit("ABC-1", {"app.py": "x = 1\n"})
        self.git("tag", "-a", "v1", "-m", "tag")
        tag, tree = self.git("rev-parse", "v1"), self.git("rev-parse", "HEAD^{tree}")
        for revision in ("HEAD", "v1", "", "--all", head[:12], head.upper() + "\n", tag, tree, "0" * 40, None):
            with self.subTest(revision=revision):
                self.assert_rejected(history_anchors(self.repo, revision, {"path": "app.py"}))

    def test_invalid_nodes_limits_and_repositories_are_warnings(self):
        head = self.commit("ABC-1", {"pkg/app.py": "x = 1\n"})
        paths = (None, "", "/pkg/app.py", "../app.py", "pkg//app.py", "a\0b", "pkg", "no.py")
        nodes = [{"path": path} for path in paths]
        nodes += [{"path": "pkg/app.py", "line_start": line} for line in (0, -1, True, "1")]
        nodes += [{"path": "pkg/app.py", "revision": "0" * 40}]
        for node in nodes:
            with self.subTest(node=node):
                self.assert_rejected(history_anchors(self.repo, head, node))
        for limit in (0, history.MAX_COMMITS + 1, True, "5"):
            with self.subTest(limit=limit):
                self.assert_rejected(history_anchors(self.repo, head, {"path": "pkg/app.py"}, limit=limit))
        self.assert_rejected(history_anchors(self.root / "absent", head, {"path": "pkg/app.py"}))

    def test_line_past_the_end_keeps_the_file_history(self):
        head = self.commit("ABC-1", {"app.py": "x = 1\n"})
        result = history_anchors(self.repo, head, {"path": "app.py", "line_start": 9})
        self.assertEqual(self.ids(result), [(head, "file_history")])
        self.assertEqual(result["warnings"], ["definition line history is unavailable"])

    def test_oversized_output_is_a_warning(self):
        head = self.commit("ABC-1 " + "private " * 200, {"app.py": "x = 1\n"})
        with patch.object(history, "MAX_OUTPUT_BYTES", 100):
            result = history_anchors(self.repo, head, {"path": "app.py", "line_start": 1})
        self.assertEqual(result["commits"], [])
        self.assertEqual(result["warnings"], ["definition line history is unavailable", "file history is unavailable"])

    def test_shallow_history_is_reported_without_false_attribution(self):
        _, second, third = self.three_commits()
        node = {"path": "pkg/app.py", "line_start": 2}
        for depth, expected in ((1, []), (2, [(third, "file_history")])):
            with self.subTest(depth=depth):
                clone = self.root / f"clone{depth}"
                self.git("clone", "-q", "--depth", str(depth), self.repo.as_uri(), str(clone))
                result = history_anchors(clone, third, node)
                self.assertEqual(self.ids(result), expected)
                self.assertEqual(len(result["warnings"]), 1)
                self.assertIn("shallow", result["warnings"][0])

    def test_real_root_commit_of_a_shallow_repository_is_kept(self):
        self.three_commits()
        clone = self.root / "clone"
        self.git("clone", "-q", "--depth", "1", self.repo.as_uri(), str(clone))
        self.repo = clone
        self.git("checkout", "-q", "--orphan", "other")
        root = self.commit("ABC-9", {"pkg/app.py": "new = 1\n"})
        result = history_anchors(clone, root, {"path": "pkg/app.py", "line_start": 1})
        self.assertEqual(self.ids(result), [(root, "definition_line")])

    def test_result_has_no_messages_code_paths_or_identities(self):
        head = self.commit("ABC-1 private subject\n\nprivate body", {"private.py": "private = 1\n"})
        for node in ({"path": "private.py", "line_start": 1}, {"path": "private-missing.py"}):
            text = json.dumps(history_anchors(self.repo, head, node)).lower()
            self.assertNotIn("private", text)
            self.assertNotIn("example.invalid", text)

    @unittest.skipIf(os.name == "nt", "uses a shell script")
    def test_repository_configuration_runs_nothing(self):
        self.commit("ABC-1", {"app.py": "x = 1\n", ".gitattributes": "*.py diff=custom\n"})
        head = self.commit("ABC-2", {"app.py": "x = 2\n"})
        marker, script = self.root / "executed", self.root / "run.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\ncat \"$1\"\n", encoding="utf-8")
        script.chmod(0o755)
        for key in ("diff.external", "diff.custom.command", "diff.custom.textconv", "gpg.program", "core.pager"):
            self.git("config", key, str(script))
        self.git("config", "log.showSignature", "true")
        self.git("config", "log.follow", "true")
        result = history_anchors(self.repo, head, {"path": "app.py", "line_start": 1})
        self.assertEqual((len(result["commits"]), result["warnings"]), (2, []))
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
