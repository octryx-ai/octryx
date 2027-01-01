"""Named declarations inside resource files: SQL objects, configuration keys and attribute rules.

Complements ``resource_graph``, which owns the file nodes. Edges here start or end at those
nodes (``file:<path>``) or at entities from this result. Values are never included.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from .diagnostics import Diagnostics, cap_warnings
from .entity_rows import EntityLimitError, EntityRows
from .references import attribute_rules
from .resource_scalars import yaml_scalars
from .resources import MAX_EDGES, MAX_FILE_CHARS, MAX_SQL_CHARS, MAX_TOTAL_CHARS, MAX_WARNINGS, index_files
from .sql_entities import SqlStatements, add_sql_entities
from .sql_plan import SqlPlan
from .template_fields import ScanStopError

MAX_ENTITIES = 100_000
MAX_KEY_CHARS = 200

_CONFIG_SUFFIXES = frozenset("ini cfg cnf conf config properties".split())
_INDENTED_VALUES = frozenset("ini cfg cnf".split())
_SECTION = re.compile(r"\[(?P<name>[\w .:/@\"-]{1,200})\]\s*(?:[#;].*)?")
_KEY = re.compile(r"(?P<key>[A-Za-z_][\w.-]*(?:\[[\w.-]*\][\w.-]*)*)[ \t]*(?:=(?!=)|:(?!//))")


def resource_entities(files: Mapping[str, str], *, sql_plan: SqlPlan | None = None) -> dict[str, Any]:
    """Return entity nodes, their edges and warnings. File nodes come from ``resource_graph``."""
    return entity_report(files, sql_plan=sql_plan)[0]


def entity_report(files: Mapping[str, str], *, sql_plan: SqlPlan | None = None) -> tuple[dict[str, Any], Diagnostics]:
    """Return ``resource_entities`` with the counts of unresolved SQL sites and warnings.

    The site count does not depend on the graph limits. ``incomplete`` tells that SQL was left out of it.
    """
    rows = EntityRows(max_nodes=MAX_ENTITIES, max_edges=MAX_EDGES)
    statements = SqlStatements(MAX_ENTITIES, plan=sql_plan)
    remaining = MAX_TOTAL_CHARS
    # Path and size problems are already reported by resource_graph for the same input.
    planned = frozenset(sql_plan.select_sql(files)) if sql_plan else frozenset()
    index = index_files(files, [], priority=planned)
    if sql_plan is not None:
        sql_plan.validate(index)
    unread_sql = _sql_count(files) != _sql_count(index)
    full = False
    ordered = sorted(index.items(), key=lambda pair: (len(pair[1]) if isinstance(pair[1], str) else 0, pair[0]))
    if planned:
        ordered.sort(key=lambda pair: pair[0] not in planned)
    for path, text in ordered:
        name = path.rpartition("/")[2]
        suffix = name.rpartition(".")[2].lower() if "." in name else ""
        sql = suffix == "sql"
        if not isinstance(text, str) or len(text) > min(remaining, MAX_SQL_CHARS if sql else MAX_FILE_CHARS):
            unread_sql = unread_sql or sql
            continue
        remaining -= len(text)
        if sql:
            # SQL is still read when the graph is full, because its unresolved sites are counted.
            if not statements.read(path, text.removeprefix("\ufeff")) and not full:
                rows.warnings["SQL declaration limit reached"] = None
        elif not full:
            try:
                _declare_file(rows, path, name, suffix, text)
            except EntityLimitError:
                full = True
    if sql_plan is not None:
        statements.projection.prepare(statements.items, sql_plan, statements.dialects, statements._dropped)
    if not full:
        try:
            add_sql_entities(rows, statements.items, dialects=statements.dialects, plan=sql_plan)
            statements.projection.emit(rows)
        except EntityLimitError:
            full = True
    if full:
        rows.warnings["entity limit reached; remaining declarations were not recorded"] = None
    unresolved, incomplete = statements.unresolved()
    warnings = list(rows.warnings)
    graph = {
        "nodes": sorted(rows.nodes.values(), key=lambda row: (row["path"], row["line_start"], row["id"])),
        "edges": sorted(rows.edges.values(), key=lambda row: row["id"]),
        # The entity limit notice is the newest entry and must survive.
        "warnings": cap_warnings(warnings, MAX_WARNINGS, keep_last=True),
    }
    truncated = len(warnings) > MAX_WARNINGS
    return graph, Diagnostics(unresolved, len(warnings), truncated, incomplete=incomplete or unread_sql)


def _sql_count(paths: Iterable[str]) -> int:
    return sum(isinstance(path, str) and path.lower().endswith(".sql") for path in paths)


def _declare_file(rows: EntityRows, path: str, name: str, suffix: str, text: str) -> None:
    if suffix in {"yaml", "yml"}:
        try:
            for scalar in yaml_scalars(text):
                keys = scalar.keys
                if keys and all(re.fullmatch(r"[A-Za-z_][\w.-]{0,120}", k) for k in keys):
                    _declare(rows, path, "config_key", keys[-1], ".".join(keys), scalar.line)
        except ScanStopError:
            rows.warnings[f"incomplete YAML keys: {path}"] = None
    elif name == ".gitattributes":
        for pattern, line in attribute_rules(text.removeprefix("\ufeff")):
            if len(pattern) <= MAX_KEY_CHARS:
                _declare(rows, path, "attribute_rule", pattern, pattern, line)
    elif suffix in _CONFIG_SUFFIXES and not name.startswith(".env"):
        for section, key, line in _config_keys(text.removeprefix("\ufeff"), suffix):
            _declare(rows, path, "config_key", key, f"{section}.{key}" if section else key, line)


def _declare(rows: EntityRows, path: str, kind: str, name: str, label: str, line: int) -> None:
    node_id, created = rows.node(path, kind, name, label, label, line, line)
    if created:
        rows.edge(f"file:{path}", node_id, "defines", line)


def _config_keys(text: str, suffix: str) -> Iterator[tuple[str, str, int]]:
    """Yield section, key and line. Continuation lines may hold values, so they are never keys."""
    if text.lstrip().startswith("<"):
        return
    section = ""
    key_indent: int | None = None
    continued = encoded = quoted = False
    for number, raw in enumerate(text.split("\n"), 1):
        content = raw.strip()
        if encoded or "-----BEGIN " in content:
            encoded = "-----END " not in content
            continue
        if quoted:
            quoted = content.count('"""') % 2 == 0
            continue
        previous, continued = continued, False
        if not content or (not previous and content[0] in "#;!"):
            continue
        continued = (len(content) - len(content.rstrip("\\"))) % 2 == 1
        if previous:
            continue
        if suffix != "properties" and content[0] == "[":
            match = _SECTION.fullmatch(content)
            section, key_indent = match["name"].strip() if match else "", None
            continue
        indent = len(raw) - len(raw.lstrip())
        if suffix in _INDENTED_VALUES and key_indent is not None and indent > key_indent:
            continue
        match = _KEY.match(content)
        quoted = content.count('"""') % 2 == 1
        if match:
            key_indent = indent
            key = match["key"]
            # A long unbroken run is more likely encoded data than a name.
            if len(key) <= (MAX_KEY_CHARS if re.search(r"[._-]", key) else 64):
                yield section, key, number


__all__ = ["resource_entities"]
