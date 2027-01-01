"""External DDL joins one database baseline, is bounded and never echoed in errors."""

import unittest
from dataclasses import FrozenInstanceError
from unittest import mock

from octryx_code_intelligence import external_schema
from octryx_code_intelligence.entities import entity_report
from octryx_code_intelligence.external_schema import SchemaBinding, bind_schemas
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan

TABLE = "CREATE TABLE dbo.customer (id int);\n"
FILES = {"a.sql": "", "a2.sql": "ALTER TABLE dbo.customer ADD note int;\n", "b.sql": "SELECT 1;", "readme.md": "text"}
ONE, TWO = SqlDatabase(("a.sql",), ("a2.sql",)), SqlDatabase((), ("b.sql",))
PLAN = SqlPlan((ONE, TWO))


def binding(source="common", anchor="a.sql", dialect="sqlserver"):
    return SchemaBinding(source, anchor, dialect)


class RejectionCase(unittest.TestCase):
    def assert_rejected(self, message, *, files=FILES, plan=PLAN, bindings=None, sources=None):
        bindings = (binding(),) if bindings is None else bindings
        sources = {"common": TABLE} if sources is None else sources
        with self.assertRaisesRegex(ValueError, message) as caught:
            bind_schemas(files, plan, bindings, sources)
        self.assertIs(type(caught.exception), ValueError)
        self.assertIsNone(caught.exception.__cause__)
        self.assertIsNone(caught.exception.__context__)
        return caught.exception


class BindingTests(unittest.TestCase):
    def test_a_binding_is_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            binding().source = "other"

    def test_simple_identifiers(self):
        for source in ("a", "Common", "core_v2", "core-2", "a" * 64):
            with self.subTest(source=source):
                self.assertEqual(binding(source).source, source)

    def test_malformed_identifiers(self):
        for source in ("", "2a", "_a", "a.b", "a/b", "..", "a b", "a\n", "\u00e4", "\uff41", "a" * 65, None, 1, ["a"]):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "identifier"):
                binding(source)

    def test_an_identifier_must_not_name_another_dialect(self):
        for source in ("postgres", "common_mysql", "common-pgsql"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "another SQL dialect"):
                binding(source)
        self.assertEqual(binding("common_mssql").source, "common_mssql")

    def test_the_anchor_is_a_canonical_sql_path(self):
        for anchor in ("", "/a.sql", "./a.sql", "db/../a.sql", "db\\a.sql", "a.txt", None, 1, ["a.sql"]):
            with self.subTest(anchor=anchor), self.assertRaisesRegex(ValueError, "anchor"):
                binding(anchor=anchor)

    def test_only_two_exact_dialects(self):
        for dialect in ("", "mssql", "postgresql", "Postgres", "oracle", None, ["postgres"]):
            with self.subTest(dialect=dialect), self.assertRaisesRegex(ValueError, "dialect"):
                binding(dialect=dialect)


class AttachTests(unittest.TestCase):
    def test_only_the_target_baseline_changes(self):
        files, sources = dict(FILES), {"common": "\ufeff" + TABLE}
        plan, added = bind_schemas(files, PLAN, (binding(),), sources)
        path = "_external_sql/sqlserver/common.sql"
        self.assertEqual(plan, SqlPlan((SqlDatabase(("a.sql", path), ("a2.sql",), dialect="sqlserver"), TWO)))
        self.assertEqual(added, {path: "\ufeff" + TABLE})
        self.assertEqual((files, sources), (FILES, {"common": "\ufeff" + TABLE}))
        self.assertEqual(PLAN, SqlPlan((ONE, TWO)))

    def test_a_migration_may_be_the_anchor(self):
        plan, _ = bind_schemas(FILES, PLAN, (binding(anchor="b.sql", dialect="postgres"),), {"common": TABLE})
        self.assertEqual(
            plan.databases, (ONE, SqlDatabase(("_external_sql/postgres/common.sql",), ("b.sql",), dialect="postgres"))
        )

    def test_one_database_accepts_different_sources(self):
        bindings = (binding("one"), binding("two"), binding("three", "a2.sql"))
        plan, added = bind_schemas(FILES, PLAN, bindings, dict.fromkeys(("three", "two", "one"), TABLE))
        paths = tuple(f"_external_sql/sqlserver/{name}.sql" for name in ("one", "two", "three"))
        self.assertEqual(plan.databases[0].baseline, ("a.sql", *paths))
        self.assertEqual(tuple(added), paths)

    def test_the_default_schema_is_kept(self):
        plan = SqlPlan((SqlDatabase(("a.sql",), default_schema="app"),))
        updated, _ = bind_schemas(FILES, plan, (binding(dialect="postgres"),), {"common": TABLE})
        self.assertEqual(updated.default_schema("_external_sql/postgres/common.sql"), "app")

    def test_no_bindings_change_nothing(self):
        plan, added = bind_schemas({**FILES, "_external_sql/x.sql": ""}, PLAN, (), {})
        self.assertIs(plan, PLAN)
        self.assertEqual(added, {})

    def test_external_tables_resolve_references_of_the_target_only(self):
        files = {**FILES, "b.sql": FILES["a2.sql"]}
        self.assertEqual(entity_report(files, sql_plan=PLAN)[1].unresolved, 2)
        plan, added = bind_schemas(files, PLAN, (binding(),), {"common": TABLE})
        self.assertEqual(entity_report({**files, **added}, sql_plan=plan)[1].unresolved, 1)


class InputTests(RejectionCase):
    def test_argument_types(self):
        self.assert_rejected("plan", plan=None)
        for bindings in ([binding()], {}, "common", ("common",), (None,)):
            with self.subTest(bindings=bindings):
                self.assert_rejected("tuple", bindings=bindings)

    def test_unknown_and_unused_sources(self):
        for sources in ({}, {"other": TABLE}, {"common": TABLE, "other": TABLE}, {"Common": TABLE}):
            with self.subTest(sources=sources):
                self.assert_rejected("exactly", sources=sources)
        self.assert_rejected("exactly", bindings=())

    def test_duplicate_identifiers_ignore_case(self):
        for other in (binding(), binding(anchor="b.sql"), binding(dialect="postgres"), binding("COMMON")):
            with self.subTest(other=other):
                self.assert_rejected(
                    "duplicate", bindings=(binding(), other), sources={"common": TABLE, "COMMON": TABLE}
                )

    def test_the_anchor_must_be_planned(self):
        files = {**FILES, "loose.sql": TABLE}
        for anchor in ("loose.sql", "missing.sql", "A.sql"):
            with self.subTest(anchor=anchor):
                self.assert_rejected("anchor", files=files, bindings=(binding(anchor=anchor),))

    def test_planned_files_must_be_present_as_text(self):
        for path in ("a.sql", "a2.sql", "b.sql"):
            self.assert_rejected("missing", files={key: text for key, text in FILES.items() if key != path})
            self.assert_rejected("missing", files={**FILES, path: b""})

    def test_planned_files_must_not_have_aliases(self):
        for alias in ("./a.sql", "x/../a.sql", ".\\a.sql"):
            with self.subTest(alias=alias):
                self.assert_rejected("ambiguous", files={**FILES, alias: ""})

    def test_the_virtual_folder_is_reserved(self):
        for path in (
            "_external_sql",
            "_external_sql/other.txt",
            "_external_sql/sqlserver/common.sql",
            "./_external_sql/sqlserver/common.sql",
            "x/../_external_sql/a.sql",
            "_external_sql\\sqlserver\\common.sql",
            "_External_SQL/a.sql",
        ):
            with self.subTest(path=path):
                self.assert_rejected("reserved", files={**FILES, path: ""})
        bind_schemas({**FILES, "db/_external_sql/a.sql": ""}, PLAN, (binding(),), {"common": TABLE})

    def test_errors_do_not_contain_supplied_data(self):
        cases = (
            {"sources": {"marker": TABLE}},
            {"sources": {"common": "SELECT 'marker'"}},
            {"bindings": (binding(anchor="marker.sql"),)},
            {"plan": SqlPlan((ONE, SqlDatabase(("marker.sql",))))},
            {"files": {**FILES, "_external_sql/marker.sql": ""}},
        )
        for case in cases:
            with self.subTest(case=case):
                self.assertNotIn("marker", str(self.assert_rejected("", **case)))
        with self.assertRaises(ValueError) as caught:
            binding("marker/")
        self.assertNotIn("marker", str(caught.exception))


class DialectTests(RejectionCase):
    def test_file_hints_of_the_whole_database_count(self):
        cases = (("postgres/x.sql", "sqlserver"), ("db/x_mssql.sql", "postgres"), ("mysql/x.sql", "postgres"))
        for path, dialect in cases:
            with self.subTest(path=path):
                plan = SqlPlan((SqlDatabase(("a.sql",), (path,)),))
                self.assert_rejected(
                    "conflicts", files={**FILES, path: ""}, plan=plan, bindings=(binding(dialect=dialect),)
                )

    def test_hints_of_other_databases_do_not_count(self):
        files = {**FILES, "postgres/x.sql": "", "mssql/x.sql": ""}
        plan = SqlPlan((SqlDatabase(("mssql/x.sql",)), SqlDatabase(("postgres/x.sql",))))
        bindings = (binding("one", "mssql/x.sql"), binding("two", "postgres/x.sql", "postgres"))
        updated, _ = bind_schemas(files, plan, bindings, {"one": TABLE, "two": TABLE})
        self.assertEqual([len(database.baseline) for database in updated.databases], [2, 2])

    def test_a_default_schema_means_postgres(self):
        self.assert_rejected("conflicts", plan=SqlPlan((SqlDatabase(("a.sql",), default_schema="app"),)))

    def test_sources_of_one_database_share_a_dialect(self):
        bindings = (binding("one"), binding("two", dialect="postgres"))
        self.assert_rejected("conflicts", bindings=bindings, sources={"one": TABLE, "two": TABLE})


class SourceTests(RejectionCase):
    def test_a_table_or_view_is_enough(self):
        for text in (TABLE, "CREATE VIEW v AS SELECT 1;", "SELECT 1;\n" + TABLE):
            with self.subTest(text=text):
                self.assertEqual(len(bind_schemas(FILES, PLAN, (binding(),), {"common": text})[1]), 1)

    def test_blank_or_non_text_sources(self):
        for text in ("", " \n\t", "\ufeff", "\ufeff\n", None, TABLE.encode(), 1):
            with self.subTest(text=text):
                self.assert_rejected("non-blank", sources={"common": text})

    def test_sources_without_a_declaration(self):
        for text in (
            "notes",
            "-- CREATE TABLE t (id int);",
            "SELECT 'CREATE TABLE t (id int)';",
            "EXEC('CREATE TABLE t (id int)');",
            "ALTER TABLE t ADD c int;",
            "CREATE INDEX i ON t (c);",
            "DO $$ BEGIN CREATE TABLE t (id int); END $$;",
        ):
            with self.subTest(text=text):
                self.assert_rejected("declares no", bindings=(binding(dialect="postgres"),), sources={"common": text})

    def test_limits_accept_the_exact_size_only(self):
        planned = sum(len(FILES[path]) for path in ("a.sql", "a2.sql", "b.sql"))
        for name, limit in (
            ("MAX_BINDINGS", 1),
            ("MAX_PLAN_PATHS", 4),
            ("MAX_SQL_CHARS", len(TABLE)),
            ("MAX_TOTAL_CHARS", planned + len(TABLE)),
        ):
            with self.subTest(name=name):
                with mock.patch.object(external_schema, name, limit):
                    bind_schemas(FILES, PLAN, (binding(),), {"common": TABLE})
                with mock.patch.object(external_schema, name, limit - 1):
                    self.assert_rejected("too (large|many)")


if __name__ == "__main__":
    unittest.main()
