"""Targeted checks for computed expressions and non-DDL cursors."""

import unittest
from unittest.mock import Mock, patch

from octryx_code_intelligence.sql_cursor import cursor_alters
from octryx_code_intelligence.sql_cursor_tokens import is_column_definition


class CursorLimitTests(unittest.TestCase):
    def test_parenthesized_size(self):
        self.assertTrue(is_column_definition("AS (left(source,(64)))"))
        self.assertFalse(is_column_definition("AS (left(source,(64; DROP TABLE t)))"))

    def test_unrelated_cursor_does_not_truncate_schema_scan(self):
        sql = "DECLARE c CURSOR FOR SELECT v FROM (VALUES ('1'), ('2')) AS t(v); OPEN c;"
        truncated = Mock()
        with patch("octryx_code_intelligence.sql_cursor.MAX_CURSOR_ROWS", 1):
            self.assertEqual(list(cursor_alters(sql, on_limit=truncated)), [])
        truncated.assert_not_called()
