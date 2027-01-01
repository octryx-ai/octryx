import json
import unittest

from octryx_code_intelligence.change_evidence import (
    MAX_FILE_COMMITS,
    MAX_SUBJECT_CHARS,
    history_insights,
    safe_subject,
    suggested_checks,
)
from octryx_code_intelligence.history import MAX_REFERENCES

HEAD, OLD = "a" * 40, "b" * 40


def codes(path, text=None, **options):
    return [row["code"] for row in suggested_checks(("repo", HEAD, path), text, **options)]


class HistoryInsightTests(unittest.TestCase):
    location = ("repo", HEAD, "src/app.py")

    def rows(self, *commits, **options):
        return history_insights(self.location, commits, **options)

    def test_the_indexed_commit_and_earlier_commits_are_told_apart(self):
        rows = self.rows(
            {"commit": HEAD, "subject": "OPS-2: cache reads because the source is slow"},
            {"commit": OLD, "subject": "OPS-1 use polling instead of events"},
        )
        self.assertEqual(
            [(row["kind"], row["code"], row["commit"], row["ticket"]) for row in rows],
            [
                ("history", "change_at_revision", HEAD, "OPS-2"),
                ("decision", "rationale_at_revision", HEAD, "OPS-2"),
                ("history", "earlier_change", OLD, "OPS-1"),
                ("decision", "earlier_rationale", OLD, "OPS-1"),
            ],
        )
        self.assertEqual({row["revision"] for row in rows}, {HEAD})
        self.assertEqual(rows[3]["subject"], "OPS-1 use polling instead of events")

    def test_no_decision_is_invented(self):
        rows = self.rows({"commit": HEAD, "subject": "OPS-3 update cache"}, {"commit": OLD, "references": ["OPS-4"]})
        self.assertEqual([row["kind"] for row in rows], ["history", "history"])
        self.assertEqual(rows[1]["ticket"], "OPS-4")
        self.assertNotIn("subject", rows[1])

    def test_each_reference_has_one_history_row_and_the_decision_is_not_repeated(self):
        url = "https://jira.example.test/browse/OPS-1"
        subject = "#7 OPS-1 other/repo#7: poll because events are lost"
        rows = self.rows({"commit": HEAD, "subject": subject, "references": ["#7", "OPS-1", url, "OPS-1"]})
        self.assertEqual(
            [(row["kind"], row["ticket"]) for row in rows],
            [
                ("history", "OPS-1"),
                ("history", "other/repo#7"),
                ("history", url),
                ("history", "#7"),
                ("decision", "OPS-1"),
            ],
        )
        self.assertEqual({(row["commit"], row["subject"]) for row in rows}, {(HEAD, subject)})

    def test_recorded_references_are_checked_again(self):
        private = "https://user:hunter2@jira.example.test/browse/OPS-1"
        rows = self.rows({"commit": HEAD, "references": [private, None, 5, "free text", "OPS-2"]})
        self.assertEqual([row["ticket"] for row in rows], ["OPS-2"])
        many = [f"OPS-{number}" for number in range(1, 100)]
        rows = self.rows({"commit": HEAD, "subject": "OPS-500", "references": many})
        self.assertEqual(len(rows), MAX_REFERENCES)

    def test_a_private_subject_is_withheld_but_its_ticket_is_kept(self):
        secrets = (
            "password=hunter2",
            "password is hunter2",
            "https://user:pass@host.test/x",
            "Bearer abcdefghijklmnop1234",
            "ghp_abcdefghij0123456789",
            "9f86d081884c7d659a2feaa0c55ad015",
            "person@example.test",
        )
        for secret in secrets:
            with self.subTest(secret=secret):
                rows = self.rows({"commit": HEAD, "subject": f"OPS-5 rotate because of {secret}"})
                self.assertEqual([(row["kind"], row["ticket"]) for row in rows], [("history", "OPS-5")])
                self.assertNotIn(secret, json.dumps(rows))
        rows = self.rows({"commit": HEAD, "subject": "plain words"}, refuse=lambda subject: "plain" in subject)
        self.assertNotIn("subject", rows[0])

    def test_a_subject_is_one_bounded_line(self):
        self.assertEqual(safe_subject("Fix  task-runner token use\n\nprivate body"), "Fix task-runner token use")
        self.assertEqual(len(safe_subject("word " * 100)), MAX_SUBJECT_CHARS)
        for value in (None, "", 5, "bad\x1b[31m"):
            self.assertIsNone(safe_subject(value))

    def test_invalid_and_repeated_commits_are_skipped_and_the_rest_is_bounded(self):
        rows = self.rows({"commit": "HEAD"}, {}, {"commit": OLD, "references": "OPS-1"}, {"commit": OLD})
        self.assertEqual([row["commit"] for row in rows], [OLD])
        self.assertNotIn("ticket", rows[0])
        many = [{"commit": f"{number:040x}"} for number in range(9)]
        self.assertEqual(len(self.rows(*many)), MAX_FILE_COMMITS)


class SuggestedCheckTests(unittest.TestCase):
    def test_indexes_are_counted_and_comments_are_not(self):
        text = (
            "-- CREATE INDEX no ON t (a);\n"
            "CREATE INDEX IF NOT EXISTS one ON app.t (a);\n"
            "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS two ON app.t (b);\n"
        )
        rows = suggested_checks(("repo", HEAD, "db/change.sql"), text)
        self.assertEqual([row["code"] for row in rows], ["sql_index", "sql_migration", "regression"])
        self.assertEqual(rows[0]["count"], 2)
        self.assertNotIn("count", rows[1])

    def test_paths_suggest_checks_without_text(self):
        self.assertEqual(codes("db/migrations/002.sql"), ["sql_migration", "regression"])
        self.assertEqual(codes("sql/V2__add.sql"), ["sql_migration", "regression"])
        self.assertEqual(codes("alembic/versions/1_add.py"), ["sql_migration", "regression"])
        self.assertEqual(codes("db/report.sql", "SELECT 1"), ["regression"])
        self.assertEqual(codes("src/app.py"), ["regression"])
        self.assertEqual(codes("docs/guide.md"), [])

    def test_deployment_pins_and_configuration(self):
        self.assertEqual(codes("deploy/app.yaml", "spec:\n  - image: app:1\n"), ["deployment_pin", "configuration"])
        self.assertEqual(codes("values.yaml", "image:\n  name: app\n"), ["configuration"])
        self.assertEqual(codes("values.yaml", "image:\n  tag: v1\n"), ["deployment_pin", "configuration"])
        self.assertEqual(codes("deploy/version.txt", pinned=True), ["deployment_pin"])
        self.assertEqual(codes("Dockerfile", "FROM base:1\n"), ["deployment_pin"])
        self.assertEqual(codes("app/.env"), ["configuration"])
        self.assertEqual(codes("package-lock.json"), [])


if __name__ == "__main__":
    unittest.main()
