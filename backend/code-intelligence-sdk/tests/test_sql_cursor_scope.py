"""SQL Server extensions are scoped to a single explicitly selected dialect and plan."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence import SqlDatabase, SqlPlan
from octryx_code_intelligence.entities import entity_report


class CursorScopeTests(unittest.TestCase):
    def test_only_planned_sql_server_files_use_the_cursor_reader(self):
        for path, planned, supported in (
            ("mssql/migrate.sql", True, True),
            ("tables-SQLServer.sql", True, True),
            ("mssql/migrate.sql", False, False),
            ("mssql/postgres/migrate.sql", True, False),
            ("db/migrate.sql", True, False),
        ):
            with self.subTest(path=path, planned=planned):
                plan = SqlPlan((SqlDatabase(migrations=(path,)),)) if planned else None
                with patch("octryx_code_intelligence.sql_cursor.cursor_alters", return_value=()) as read:
                    entity_report({path: "SELECT 1;"}, sql_plan=plan)
                    self.assertEqual(read.called, supported)
