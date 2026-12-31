"""Unreadable PL/pgSQL DO blocks mark the scan incomplete; materialized views in blocks are read."""

import unittest

from octryx_code_intelligence.entities import entity_report
from octryx_code_intelligence.sql_ddl import read_ddl

TABLE = "CREATE TABLE a (id int);"
VIEW = "CREATE MATERIALIZED VIEW IF NOT EXISTS v AS SELECT 1 AS id;\nCREATE UNIQUE INDEX i ON v (id);\n"
VIEW_BLOCK = f"DO $$ BEGIN {VIEW}END $$;"


def reports(text):
    """Return how often the reader reports missing declarations."""
    calls = []
    list(read_ddl(text, on_limit=lambda: calls.append(True)))
    return len(calls)


class IncompleteScanTests(unittest.TestCase):
    def test_unreadable_blocks_are_reported_once(self):
        for text in (
            f"DO $$ BEGIN {TABLE} $$;",
            f"DO $$ BEGIN IF true THEN {TABLE} END LOOP; END $$;",
            f"DO $$ BEGIN {TABLE} END $$ LANGUAGE plpgsql unexpected;",
            f"DO LANGUAGE plpgsql $$ {TABLE} $$;",
            f"DO $$ BEGIN {TABLE} END;",
            f"DO 'BEGIN {TABLE} END';",
            f"DO E'BEGIN {TABLE} END' LANGUAGE plpgsql;",
        ):
            with self.subTest(text=text):
                self.assertEqual(reports(text), 1)

    def test_other_statements_are_not_reported(self):
        for text in (
            f"DO $$ BEGIN {TABLE} END $$;",
            "DO $$ not a block $$ LANGUAGE plperl;",
            "DO LANGUAGE plpython3u $$ not a block $$;",
            "DO 'not a block' LANGUAGE plperl;",
            "INSERT INTO a VALUES (1) ON CONFLICT DO NOTHING;",
            "INSERT INTO a VALUES (1) ON CONFLICT DO NOTHING",
            "INSERT INTO a VALUES (1) ON CONFLICT (id) DO UPDATE SET id = 2;",
            "-- DO $$ BEGIN $$;\nSELECT 'DO $$ BEGIN $$;';",
        ):
            with self.subTest(text=text):
                self.assertEqual(reports(text), 0)

    def test_report_is_incomplete_and_keeps_later_declarations(self):
        graph, diagnostics = entity_report({"a.sql": f"DO $$ BEGIN $$;\n{TABLE}"})
        self.assertTrue(diagnostics.incomplete)
        self.assertEqual({node["qualified_name"] for node in graph["nodes"]}, {"a", "a.id"})


class MaterializedViewTests(unittest.TestCase):
    def test_block_and_top_level_declarations_are_equal(self):
        items = list(read_ddl(VIEW_BLOCK))
        self.assertEqual([item.name[0].text for item in items], ["v", "i"])
        self.assertEqual(items, list(read_ddl(VIEW)))

    def test_index_in_a_block_resolves_to_its_view(self):
        graph, diagnostics = entity_report({"a.sql": VIEW_BLOCK})
        self.assertEqual((diagnostics.unresolved, diagnostics.incomplete), (0, False))
        self.assertEqual(graph["warnings"], [])
        self.assertIn("indexes", {edge["relation"] for edge in graph["edges"]})


if __name__ == "__main__":
    unittest.main()
