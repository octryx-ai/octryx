import unittest

from octryx_code_intelligence import lineage
from octryx_code_intelligence.lineage import HistoricalChange, HistoricalCommit, LineageSelection


def commit(number, *parents, references=()):
    return HistoricalCommit(str(number) * 40, tuple(str(p) * 40 for p in parents), "2024-01-01", tuple(references))


def index(*commits):
    return {item.id: item for item in commits}


class ChainTests(unittest.TestCase):
    def test_only_first_parents_are_followed(self):
        merge, side, base, root = commit(4, 2, 3), commit(3, 2), commit(2, 1), commit(1)
        commits = index(merge, side, base, root)
        self.assertEqual(lineage.first_parent_chain(commits, merge.id, 10), ([merge, base, root], True))
        self.assertEqual(lineage.first_parent_chain(commits, merge.id, 2), ([merge, base], False))

    def test_missing_commits_end_the_chain(self):
        head = commit(2, 1)
        self.assertEqual(lineage.first_parent_chain(index(head), head.id, 10), ([head], False))
        self.assertEqual(lineage.first_parent_chain({}, head.id, 10), ([], False))

    def test_cycles_are_rejected(self):
        with self.assertRaises(ValueError):
            lineage.first_parent_chain(index(commit(1, 2), commit(2, 1)), "1" * 40, 10)

    def test_merged_parents_add_references_but_the_first_parent_does_not(self):
        merge = commit(4, 2, 3, references=["#7"])
        commits = index(merge, commit(3, 2, references=["DEMO-3", "#7"]), commit(2, references=["DEMO-2"]))
        self.assertEqual(lineage.lineage_references(merge, commits), ["#7", "DEMO-3"])
        self.assertEqual(lineage.lineage_references(merge, {}), ["#7"])


class SelectionTests(unittest.TestCase):
    def test_only_allowed_files_and_newest_rows_are_kept(self):
        selection = LineageSelection({"a.sql"})
        for number in range(1, lineage.MAX_FILE_ROWS + 3):
            selection.add([HistoricalChange(commit(number), name, None) for name in ("a.sql", "private.sql")])
        self.assertEqual(list(selection.changes), ["a.sql"])
        kept = [change.commit.id for change in selection.changes["a.sql"]]
        self.assertEqual(kept, [commit(n).id for n in range(1, lineage.MAX_FILE_ROWS + 1)])
        self.assertTrue(selection.limited)

    def test_a_deletion_never_has_the_same_content(self):
        change = HistoricalChange(commit(1), "a.sql", None, True)
        row = lineage.lineage_row(change, ["DEMO-1"], same_content=True, checks=["sql_index"])
        self.assertEqual(
            row,
            {
                "commit": "1" * 40,
                "references": ["DEMO-1"],
                "basis": "first_parent",
                "date": "2024-01-01",
                "same_content": False,
                "checks": ["sql_index"],
            },
        )


class CheckTests(unittest.TestCase):
    def test_codes(self):
        digest = b"@sha256:" + b"a" * 64
        cases = [
            ("db/a.sql", b"create unique index i on t (c);", ["sql_index"]),
            ("db/a.sql", b"-- create index i\n/* drop index i */ select 'create index i';", []),
            ("db/a.sql", b"ALTER TABLE t ADD c int; DROP INDEX i;", ["sql_index", "sql_migration"]),
            ("db/migrations/a.sql", None, ["sql_migration"]),
            ("db/V1_2__add.sql", b"select 1", ["sql_migration"]),
            ("db/view.sql", b"select 1", []),
            ("deploy/app.yaml", b"  - image: registry.example:5000/app:1.2\r\n", ["deployment_pin", "configuration"]),
            ("deploy/app.yaml", b"image: registry.example:5000/app\n", ["configuration"]),
            ("deploy/app.yaml", b"image: app:{{ .Values.tag }}\n", ["configuration"]),
            ("deploy/app.yaml", b"image: app" + digest, ["deployment_pin", "configuration"]),
            ("deploy/values.yaml", b"image:\n  repository: app\n  tag: 1.2\n", ["deployment_pin", "configuration"]),
            ("app/values.yaml", b"tag: blue\n", ["configuration"]),
            ("argo/app.yaml", b"targetRevision: v1.2\n", ["deployment_pin", "configuration"]),
            ("argo/app.yaml", b"targetRevision: main\n", ["configuration"]),
            ("chart/Chart.yaml", b"version: 1.2.3\n", ["deployment_pin", "configuration"]),
            ("Dockerfile", b"FROM python:3.12 AS base\n", ["deployment_pin"]),
            ("Dockerfile", b"FROM base\n", []),
            ("app.properties", None, ["configuration"]),
            ("src/app.py", b"image: app:1\n", []),
        ]
        for path, content, expected in cases:
            with self.subTest(path=path, content=content):
                self.assertEqual(lineage.check_codes(path, content), expected)

    def test_large_content_falls_back_to_the_path(self):
        content = b"create index i on t (c);" + b" " * lineage.MAX_CONTENT_BYTES
        self.assertEqual(lineage.check_codes("a.sql", content), [])

    def test_blob_id_matches_git(self):
        self.assertEqual(lineage.blob_id(b""), "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")


if __name__ == "__main__":
    unittest.main()
