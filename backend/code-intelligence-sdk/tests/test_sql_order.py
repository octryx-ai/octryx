"""An explicit plan limits SQL references to files that ran before, in the graph and in the counts."""

import unittest

from octryx_code_intelligence.entities import entity_report
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan

ITEM = "CREATE TABLE item (id int);\n"
ADD_LABEL = "ALTER TABLE item ADD COLUMN label text;\n"
INDEX_ID = "CREATE INDEX by_id ON item (id);\n"
INDEX_LABEL = "CREATE INDEX by_label ON item (label);\n"
PADDING = "-- padding\n" * 20

PLAN = SqlPlan((SqlDatabase(baseline=("base.sql",), migrations=("first.sql", "second.sql", "third.sql")),))


def report(files, plan=PLAN):
    """Report ``files``, with empty text for every other file that the plan lists."""
    listed = (
        [path for database in plan.databases for path in (*database.baseline, *database.migrations)] if plan else []
    )
    return entity_report({**dict.fromkeys(listed, ""), **files}, sql_plan=plan)


class OrderTestCase(unittest.TestCase):
    def links(self, files, plan=PLAN, relation="indexes"):
        """Return source path, target path and target name per edge, and the unresolved count."""
        graph, diagnostics = report(files, plan)
        self.assertEqual(len(graph["warnings"]), diagnostics.unresolved, graph["warnings"])
        nodes = {node["id"]: (node["path"], node["qualified_name"]) for node in graph["nodes"]}
        found = {
            (nodes[edge["source_node_id"]][0], *nodes[edge["target_node_id"]])
            for edge in graph["edges"]
            if edge["relation"] == relation
        }
        return found, diagnostics.unresolved


class TableOrderTests(OrderTestCase):
    def test_earlier_tables_are_visible(self):
        for path in ("base.sql", "first.sql", "second.sql"):
            with self.subTest(path=path):
                files = {"second.sql": INDEX_ID}
                files[path] = ITEM + files.get(path, "")
                expected = {("second.sql", path, "item"), ("second.sql", path, "item.id")}
                self.assertEqual(self.links(files), (expected, 0))

    def test_later_tables_are_not_visible(self):
        for path in ("base.sql", "first.sql"):
            with self.subTest(path=path):
                self.assertEqual(self.links({path: INDEX_ID, "second.sql": ITEM}), (set(), 1))

    def test_a_later_table_cannot_be_altered(self):
        graph, diagnostics = report({"first.sql": ADD_LABEL, "second.sql": ITEM})
        self.assertEqual(diagnostics.unresolved, 1)
        self.assertNotIn("alters", {edge["relation"] for edge in graph["edges"]})
        self.assertNotIn("item.label", {node["qualified_name"] for node in graph["nodes"]})

    def test_only_visible_tables_make_a_name_ambiguous(self):
        files = {"base.sql": ITEM, "first.sql": INDEX_ID, "second.sql": ITEM, "third.sql": INDEX_ID}
        expected = {("first.sql", "base.sql", "item"), ("first.sql", "base.sql", "item.id")}
        self.assertEqual(self.links(files), (expected, 1))

    def test_a_later_lost_search_path_does_not_make_a_name_uncertain(self):
        lost = "SET search_path TO app;\nRESET ALL;\n"
        files = {"base.sql": ITEM, "first.sql": INDEX_ID, "second.sql": lost + ITEM}
        expected = {("first.sql", "base.sql", "item"), ("first.sql", "base.sql", "item.id")}
        self.assertEqual(self.links(files), (expected, 0))

    def test_databases_are_separate(self):
        plan = SqlPlan(
            (
                SqlDatabase(baseline=("a/base.sql",), migrations=("a/first.sql",)),
                SqlDatabase(baseline=("b/base.sql",), migrations=("b/first.sql",)),
            )
        )
        files = {"a/base.sql": ITEM, "a/first.sql": INDEX_ID, "b/base.sql": ITEM, "b/first.sql": INDEX_ID}
        expected = {(f"{db}/first.sql", f"{db}/base.sql", name) for db in "ab" for name in ("item", "item.id")}
        self.assertEqual(self.links(files, plan), (expected, 0))
        del files["b/base.sql"]
        self.assertEqual(self.links(files, plan)[1], 1)

    def test_unlisted_files_see_only_unlisted_files(self):
        files = {"base.sql": ITEM, "loose.sql": INDEX_ID}
        self.assertEqual(self.links(files), (set(), 1))
        files["other.sql"] = ITEM
        expected = {("loose.sql", "other.sql", "item"), ("loose.sql", "other.sql", "item.id")}
        self.assertEqual(self.links(files), (expected, 0))
        self.assertEqual(self.links({"loose.sql": ITEM, "first.sql": INDEX_ID}), (set(), 1))


class ColumnOrderTests(OrderTestCase):
    def test_columns_are_visible_from_their_migration_on(self):
        files = {
            "base.sql": ITEM + INDEX_LABEL,
            "first.sql": INDEX_LABEL,
            "second.sql": ADD_LABEL + INDEX_LABEL,
            "third.sql": INDEX_LABEL,
        }
        expected = {(path, "base.sql", "item") for path in files}
        expected |= {(path, "second.sql", "item.label") for path in ("second.sql", "third.sql")}
        self.assertEqual(self.links(files), (expected, 2))

    def test_foreign_keys_do_not_use_later_columns(self):
        child = "CREATE TABLE child (label text REFERENCES item (label));\n"
        files = {"base.sql": ITEM, "first.sql": child, "second.sql": ADD_LABEL}
        table = ("first.sql", "base.sql", "item")
        self.assertEqual(self.links(files, relation="references")[1], 1)
        self.assertIn(table, self.links(files, relation="references")[0])
        files = {"base.sql": ITEM, "first.sql": ADD_LABEL, "second.sql": child}
        expected = {("second.sql", "base.sql", "item"), ("second.sql", "first.sql", "item.label")}
        self.assertEqual(self.links(files, relation="references"), (expected, 0))

    def test_the_earliest_of_repeated_additions_is_used(self):
        # Files are read by size, which must not decide which addition counts.
        for first, second in (("", PADDING), (PADDING, "")):
            with self.subTest(first=len(first)):
                files = {
                    "base.sql": ITEM,
                    "first.sql": first + ADD_LABEL + INDEX_LABEL,
                    "second.sql": second + ADD_LABEL + INDEX_LABEL,
                    "third.sql": INDEX_LABEL,
                }
                sources = ("first.sql", "second.sql", "third.sql")
                expected = {(path, "base.sql", "item") for path in sources}
                expected |= {(path, "first.sql", "item.label") for path in sources}
                self.assertEqual(self.links(files), (expected, 0))
                nodes = report(files)[0]["nodes"]
                self.assertEqual([n["path"] for n in nodes if n["qualified_name"] == "item.label"], ["first.sql"])

    def test_baseline_files_see_each_other(self):
        plan = SqlPlan((SqlDatabase(baseline=("a.sql", "b.sql", "c.sql"), migrations=("first.sql",)),))
        files = {"a.sql": INDEX_LABEL, "b.sql": ADD_LABEL, "c.sql": ITEM}
        expected = {("a.sql", "c.sql", "item"), ("a.sql", "b.sql", "item.label")}
        self.assertEqual(self.links(files, plan), (expected, 0))

    def test_visible_columns_of_another_dialect_stay_open(self):
        plan = SqlPlan((SqlDatabase(baseline=("base.sql",), migrations=("postgres/add.sql", "mssql/ix.sql")),))
        files = {"base.sql": ITEM, "postgres/add.sql": ADD_LABEL, "mssql/ix.sql": INDEX_LABEL}
        self.assertEqual(self.links(files, plan), ({("mssql/ix.sql", "base.sql", "item")}, 1))


class WithoutPlanTests(OrderTestCase):
    def test_file_order_is_not_guessed(self):
        files = {"first.sql": INDEX_LABEL, "second.sql": ADD_LABEL, "third.sql": ITEM}
        expected = {("first.sql", "third.sql", "item"), ("first.sql", "second.sql", "item.label")}
        self.assertEqual(self.links(files, None), (expected, 0))

    def test_unlisted_files_resolve_as_without_a_plan(self):
        files = {"x.sql": INDEX_LABEL, "y.sql": ADD_LABEL, "z.sql": ITEM, "w.sql": PADDING + ADD_LABEL}
        self.assertEqual(report(files), entity_report(files))


if __name__ == "__main__":
    unittest.main()
