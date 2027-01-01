"""Resource declarations, and file mentions in scripts, Markdown and attribute files."""

import json
import unittest
from unittest.mock import patch

from octryx_code_intelligence import Snapshot, entities
from octryx_code_intelligence.entities import resource_entities
from octryx_code_intelligence.resources import resource_graph


def names(files, kind):
    return {node["qualified_name"] for node in resource_entities(files)["nodes"] if node["node_type"] == kind}


def relations(files, *kinds):
    graph = resource_entities(files)
    labels = {node["id"]: node["qualified_name"] for node in graph["nodes"]}
    return {
        (
            labels.get(edge["source_node_id"], edge["source_node_id"]),
            labels.get(edge["target_node_id"], edge["target_node_id"]),
            edge["relation"],
            edge["line"],
        )
        for edge in graph["edges"]
        if edge["relation"] in kinds
    }


def links(files):
    return {
        (
            edge["source_node_id"].removeprefix("file:"),
            edge["target_node_id"].removeprefix("file:"),
            edge["relation"],
            edge["line"],
        )
        for edge in resource_graph(files)["edges"]
    }


class SqlTests(unittest.TestCase):
    def test_tables_columns_keys_and_indexes(self):
        files = {
            "db/a.sql": 'CREATE TABLE IF NOT EXISTS app."Parent Item" (\n'
            '  "Id" bigint PRIMARY KEY,\n'
            "  amount numeric(10, 2) DEFAULT 0\n"
            ");\n"
            "CREATE TABLE app.child (\n"
            "  id bigint,\n"
            '  parent_id bigint REFERENCES app."Parent Item" ("Id"),\n'
            "  CONSTRAINT pk PRIMARY KEY (id)\n"
            ");\n",
            "db/b.sql": "CREATE UNIQUE INDEX child_parent ON APP.CHILD USING btree (Parent_Id DESC, lower(id));\n",
        }
        graph = resource_entities(files)
        self.assertEqual(graph["warnings"], [])
        self.assertEqual(names(files, "table"), {"app.Parent Item", "app.child"})
        self.assertEqual(
            names(files, "column"),
            {"app.Parent Item.Id", "app.Parent Item.amount", "app.child.id", "app.child.parent_id"},
        )
        self.assertEqual(
            relations(files, "references", "indexes"),
            {
                ("app.child", "app.Parent Item", "references", 7),
                ("app.child.parent_id", "app.Parent Item.Id", "references", 7),
                ("APP.CHILD.child_parent", "app.child", "indexes", 1),
                ("APP.CHILD.child_parent", "app.child.parent_id", "indexes", 1),
            },
        )
        table = next(node for node in graph["nodes"] if node["qualified_name"] == "app.child")
        self.assertEqual((table["name"], table["line_start"], table["line_end"]), ("child", 5, 9))

    def test_other_quoting_styles_and_inline_indexes(self):
        files = {
            "a.sql": "CREATE TABLE `item` (`id` int, `note` varchar(9) DEFAULT 'it\\'s; x', "
            "KEY `by_note` (`note`(5)));\n"
            "CREATE TABLE second (id int);\n",
            "b.sql": "CREATE TABLE [dbo].[Order] ([Id] int, key varchar(10))\nGO\nCREATE TABLE plain (id int)\nGO\n",
        }
        self.assertEqual(names(files, "table"), {"item", "second", "dbo.Order", "plain"})
        self.assertEqual(
            names(files, "column"), {"item.id", "item.note", "second.id", "dbo.Order.Id", "dbo.Order.key", "plain.id"}
        )
        self.assertEqual(
            relations(files, "indexes"),
            {("item.by_note", "item", "indexes", 1), ("item.by_note", "item.note", "indexes", 1)},
        )

    def test_alter_adds_columns_and_foreign_keys(self):
        files = {
            "1.sql": "CREATE TABLE a (id int);\nCREATE TABLE b (id int);\n",
            "2.sql": "ALTER TABLE ONLY b ADD COLUMN a_id int,\n"
            " ADD CONSTRAINT fk FOREIGN KEY (a_id) REFERENCES a (id);\n",
        }
        self.assertEqual(resource_entities(files)["warnings"], [])
        self.assertIn("b.a_id", names(files, "column"))
        self.assertEqual(
            relations(files, "alters", "references"),
            {
                ("file:2.sql", "b", "alters", 1),
                ("b", "a", "references", 2),
                ("b.a_id", "a.id", "references", 2),
            },
        )

    def test_missing_schema_and_ambiguity_are_reported_not_guessed(self):
        files = {
            "a.sql": "CREATE TABLE app.t (id int);",
            "b.sql": "CREATE TABLE same (id int);",
            "c.sql": "CREATE TABLE same (id int);",
            "d.sql": "CREATE INDEX i ON t (id);\nCREATE INDEX j ON same (id);\n",
        }
        self.assertEqual(relations(files, "indexes"), set())
        self.assertEqual(
            resource_entities(files)["warnings"],
            ["unresolved SQL reference: d.sql:1", "unresolved SQL reference: d.sql:2"],
        )

    def test_comments_strings_bodies_and_data_are_not_declarations(self):
        files = {
            "a.sql": "-- CREATE TABLE no1 (id int);\n/* CREATE TABLE no2 (id int); */\n"
            "SELECT 'CREATE TABLE no3 (id int);';\nDO $x$ CREATE TABLE no4 (id int); $x$;\n"
            "COPY t FROM stdin;\nit's\tCREATE TABLE no5 (id int);\n\\.\nCREATE TABLE yes (id int);\n"
            "CREATE TABLE broken (id int"
        }
        self.assertEqual(names(files, "table"), {"yes", "broken"})
        self.assertEqual(names(files, "column"), {"yes.id"})


class ConfigurationTests(unittest.TestCase):
    def test_keys_without_values_or_continuations(self):
        marker = "syntheticmarker"
        files = {
            "a.ini": f"[main]\nname = {marker}\nlist = one\n  {marker} = two\n[other]\nname: {marker}\n; no = x\n",
            "b.properties": f"app.name={marker}\napp.long=x\\\n  {marker}=y\n! no=x\n",
            "c.conf": f"limit = 5\ncert = -----BEGIN KEY-----\n{marker}=\n-----END KEY-----\nurl http://{marker}\n",
            "d.config": f'<a key="{marker}"/>',
            ".env": f"KEY={marker}\n",
        }
        self.assertEqual(
            names(files, "config_key"), {"main.name", "main.list", "other.name", "app.name", "app.long", "limit"}
        )
        self.assertNotIn(marker, json.dumps(resource_entities(files)))


class MentionTests(unittest.TestCase):
    def test_shell_includes_and_paths(self):
        files = {
            "bin/run.sh": '#!/bin/sh\nHERE="$(cd "$(dirname "$0")" && pwd)"\n. "$HERE/lib.sh"\n'
            'source "$(dirname "${BASH_SOURCE[0]}")/../etc/env.sh"\npsql -f db/a.sql # db/no.sql\n'
            "echo db/no.sql\ncat <<EOF\ndb/no.sql\nEOF\n./bin/tool.sh > db/no.sql\n$OTHER/no.sql\n",
            "bin/lib.sh": "",
            "bin/tool.sh": "",
            "etc/env.sh": "",
            "db/a.sql": "",
            "db/no.sql": "",
        }
        self.assertEqual(
            links(files),
            {
                ("bin/run.sh", "bin/lib.sh", "includes", 3),
                ("bin/run.sh", "etc/env.sh", "includes", 4),
                ("bin/run.sh", "db/a.sql", "references", 5),
                ("bin/run.sh", "bin/tool.sh", "references", 10),
            },
        )
        self.assertEqual(resource_graph(files)["warnings"], [])

    def test_ambiguous_working_directory_and_missing_include(self):
        self.assertEqual(links({"a/x.sh": ". lib/b.sh", "a/lib/b.sh": "", "lib/b.sh": ""}), set())
        self.assertEqual(resource_graph({"x.sh": ". ./no.sh"})["warnings"], ["unresolved reference: x.sh:1"])

    def test_powershell_and_batch(self):
        files = {
            "s/a.ps1": '<#\n. ./no.ps1\n#>\n. "$PSScriptRoot\\lib.ps1"\n& ./s/run.ps1 -Fast\nImport-Module Common\n',
            "s/b.cmd": 'rem call no.ps1\r\n@call "%~dp0c.bat" one\r\n',
            "s/lib.ps1": "",
            "s/run.ps1": "",
            "s/no.ps1": "",
            "s/c.bat": "",
        }
        self.assertEqual(
            links(files),
            {
                ("s/a.ps1", "s/lib.ps1", "includes", 4),
                ("s/a.ps1", "s/run.ps1", "references", 5),
                ("s/b.cmd", "s/c.bat", "references", 2),
            },
        )

    def test_markdown_links(self):
        files = {
            "docs/a.md": "[b](b.md#part) and ![i](<my file.md>)\n`[no](no.md)`\n```\n[no](no.md)\n```\n"
            '[root](/src/app.py "title") [web](https://example.com/no.md)\n[ref]: ../src/lib.py\nno.md\n'
            "<!--\n[no](no.md)\n-->\n[missing](missing.md)\n",
            "docs/b.md": "",
            "docs/my file.md": "",
            "docs/no.md": "",
            "src/app.py": "",
            "src/lib.py": "",
        }
        self.assertEqual(
            links(files),
            {
                ("docs/a.md", "docs/b.md", "references", 1),
                ("docs/a.md", "docs/my file.md", "references", 1),
                ("docs/a.md", "src/app.py", "references", 6),
                ("docs/a.md", "src/lib.py", "references", 7),
            },
        )
        self.assertEqual(resource_graph(files)["warnings"], [])

    def test_attribute_rules(self):
        files = {
            ".gitattributes": "# no\n* text=auto\n/run.sh eol=lf\n[attr]custom text\nbare\n",
            "run.sh": "",
        }
        self.assertEqual(names(files, "attribute_rule"), {"*", "/run.sh"})
        self.assertEqual(links(files), {(".gitattributes", "run.sh", "references", 3)})


class ContractTests(unittest.TestCase):
    FILES = {
        "a.ini": "a.ini = 1\nother = 2\n",
        "b.sql": "CREATE TABLE t (id int);\nCREATE INDEX i ON t (id);\n",
        ".gitattributes": "a.ini text\n",
    }

    def test_combined_graph_is_valid_and_files_stay_selectable(self):
        files, extra = resource_graph(self.FILES), resource_entities(self.FILES)
        self.assertNotIn("file", {node["node_type"] for node in extra["nodes"]})
        self.assertTrue(all(len(node["id"]) <= 255 for node in extra["nodes"]))
        snapshot = Snapshot("r", "v", files["nodes"] + extra["nodes"], files["edges"] + extra["edges"])
        for path in self.FILES:
            file_id = f"file:{path}"
            self.assertEqual(snapshot.impact(node_id=file_id)["seed_ids"], [file_id])
            tables = [n["id"] for n in extra["nodes"] if n["node_type"] == "table" and n["path"] == path]
            self.assertEqual(snapshot.impact(path=path)["seed_ids"], [file_id, *tables])
        index = snapshot.impact("t.id")["paths"]
        self.assertTrue(any(item["relations"] == ["indexes"] and item["evidence"] == "static" for item in index))

    def test_input_order_and_limits(self):
        self.assertEqual(resource_entities(self.FILES), resource_entities(dict(reversed(self.FILES.items()))))
        self.assertEqual(resource_entities({}), {"nodes": [], "edges": [], "warnings": []})
        with patch.object(entities, "MAX_ENTITIES", 1):
            graph = resource_entities(self.FILES)
        self.assertEqual(len(graph["nodes"]), 1)
        self.assertEqual(graph["warnings"], ["entity limit reached; remaining declarations were not recorded"])


if __name__ == "__main__":
    unittest.main()


class RepeatedAlterTests(unittest.TestCase):
    def test_repeated_table_references_do_not_displace_later_declarations(self):
        files = {
            "a.sql": "ALTER TABLE item DISABLE TRIGGER something;\n" * 10 + "ALTER TABLE item ADD detail INT;",
            "b.sql": "CREATE TABLE item (id INT);",
        }
        with patch.object(entities, "MAX_ENTITIES", 5):
            self.assertEqual(names(files, "column"), {"item.id", "item.detail"})
            self.assertEqual(relations(files, "alters"), {("file:a.sql", "item", "alters", 1)})
            self.assertEqual(resource_entities(files)["warnings"], [])
