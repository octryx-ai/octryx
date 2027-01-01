from datetime import date
from unittest import TestCase

from octryx_knowledge.code_decisions import anchor_for, decision_report


class CodeDecisionTests(TestCase):
    node = {"path": "lib/io.py", "name": "write"}
    history = {
        "commits": [{"references": ["OPS-1", "#7"], "commit": "a" * 40, "date": "2025-02-01", "basis": "file_history"}]
    }

    def test_title_requires_an_exact_project_ticket(self):
        for title in ("OPS-10", "OPS-1b", "other OPS-1", "#7", "OPS-1-other"):
            self.assertIsNone(anchor_for(self.node, self.history, title=title, text="OPS-1"))
        link = anchor_for(self.node, self.history, title="[OPS-1] storage", text="write")
        self.assertEqual(link["kind"], "commit_ticket")
        self.assertFalse(link["path_mentioned"])

    def test_only_exact_path_and_symbol(self):
        for text in ("lib/io.py", "write", "lib/io.py writer", "other/lib/io.py write", "lib/io.py.bak write"):
            self.assertIsNone(anchor_for(self.node, {}, title="", text=text))
        link = anchor_for(self.node, {}, title="lib/io.py", text="write()")
        self.assertEqual(link["kind"], "path_and_symbol")

    def test_keep_withdrawals_and_revisions_separate(self):
        def signal(key, kind, day=None):
            return dict(
                evidence_key=key, signals=[kind], recorded_on=day, validity="unknown", recorded_after_cutoff=False
            )

        context = {
            "signals": [
                signal("r:1", "supersession"),
                signal("r:2", "reason", "2026-01-01"),
                signal("other:1", "reason"),
            ],
            "truncated": True,
        }
        report = decision_report(context, {"r": {}}, observed_on=date(2025, 2, 1), limits=[])
        self.assertEqual(report["status"], "no_rationale_found")
        self.assertEqual([s["role"] for s in report["records"][0]["signals"]], ["withdrawal", "outside_interval"])
        self.assertIn("signal_limit", report["coverage"]["limits"])
