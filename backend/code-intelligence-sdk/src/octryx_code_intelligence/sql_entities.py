"""Entity rows for SQL tables, views, columns, indexes and foreign keys."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import chain
from typing import TYPE_CHECKING, Any

from .entity_rows import EntityRows
from .sql_ddl import ForeignKey, Index, Relation, name_keys, name_label, read_ddl
from .sql_dialects import dialect_labels
from .sql_projection import Projection
from .sql_resolution import Table as _Table
from .sql_resolution import Tables as _Tables
from .sql_resolution import add_default_edges, find_table, match_table
from .sql_scope import FileLabels, qualify_ddl
from .sql_tokens import postgres_identifiers
from .sql_values_ddl import values_alters

if TYPE_CHECKING:
    from .sql_plan import SqlPlan


class SqlStatements:
    """Count unresolved sites independently of graph limits and deduplication."""

    def __init__(self, limit: int, *, plan: SqlPlan | None = None) -> None:
        self.items: list[tuple[str, Relation | Index]] = []
        self._limit = limit
        self._plan = plan
        self.projection = Projection(limit)
        self.dialects: dict[str, frozenset[str]] = {}
        # Lines of every ALTER per file and table. Repeats have a separate budget of ``limit`` lines.
        self._alters: dict[tuple[str, tuple[str, ...]], set[int]] = {}
        self._repeats = 0
        self._token_limit = False
        self._cut_alters: set[tuple[str, tuple[str, ...]]] = set()
        # Set once a declaration is dropped: the tables that the kept declarations name.
        self._named: set[tuple[str, ...]] | None = None
        self._dropped: set[tuple[str, ...]] = set()

    def _statement_cut(self) -> None:
        self._token_limit = True

    def read(self, path: str, text: str) -> bool:
        with postgres_identifiers(
            bool(self._plan and (self._plan.default_schema(path) or self._plan.dialect(path) == "postgres"))
        ):
            return self._read(path, text)

    def _read(self, path: str, text: str) -> bool:
        complete = True
        dialect = self._plan.dialect(path) if self._plan else None
        labels = {dialect} if dialect else dialect_labels(path)
        items = read_ddl(text, sqlserver=labels == {"sqlserver"}, on_limit=self._statement_cut)
        closed: set[tuple[str, ...]] = set()
        schema = self._plan.default_schema(path) if self._plan else None
        if schema and labels - {"postgres"}:
            raise ValueError("PostgreSQL default schema conflicts with the SQL dialect")
        if schema:
            labels.add("postgres")
            self.projection.read_guards(path, text, schema, self._statement_cut)
            items = chain(items, values_alters(text, on_limit=self._statement_cut))
        elif labels == {"sqlserver"} and self._plan and self._plan.includes(path):
            from .sql_cursor import cursor_alters

            items = chain(items, cursor_alters(text, on_limit=self._statement_cut))
        scoped = qualify_ddl(
            text, items, on_schema=lambda: labels.add("postgres"), closed=closed, default_schema=schema
        )
        for item in scoped:
            alter = isinstance(item, Relation) and item.kind == "alter"
            key = (path, name_keys(item.name))
            if (
                alter
                and key in self._alters
                and not (item.columns or item.foreign_keys or item.indexes or item.defaults)
            ):
                self._repeat(key, item.start)
            elif len(self.items) >= self._limit:
                complete = False
                self._drop(item)
            else:
                if alter:
                    self._alters.setdefault(key, set()).add(item.start)
                self.items.append((path, item))
        self.dialects[path] = file_labels = FileLabels(labels)
        file_labels.closed = frozenset(closed)
        return complete

    def unresolved(self) -> tuple[int, bool]:
        """Return the number of distinct unresolved path and line pairs, and whether some may be missing."""
        tables = self._tables()
        sites = self.projection.missing.copy()
        incomplete = self._token_limit or self._named is not None
        for (path, keys), lines in self._alters.items():
            if keys not in self._dropped and match_table(tables, path, keys) is None:
                sites.update((path, line) for line in lines)
                incomplete = incomplete or (path, keys) in self._cut_alters
        for path, item in self.items:
            if isinstance(item, Relation):
                if item.defaults and name_keys(item.name) not in self._dropped:
                    if (table := find_table(tables, path, item.name)) and any(
                        not table.has(c.key, tables, path) for c in item.defaults
                    ):
                        sites.add((path, item.start))
                sites.update((path, key.line) for key in item.foreign_keys if self._open_key(tables, path, item, key))
            indexes = [item] if isinstance(item, Index) else item.indexes
            sites.update((path, index.start) for index in indexes if self._open_index(tables, path, index))
        return len(sites), incomplete or self.projection.incomplete

    def _repeat(self, key: tuple[str, tuple[str, ...]], line: int) -> None:
        lines = self._alters[key]
        if line in lines:
            return
        if self._repeats >= self._limit:
            self._cut_alters.add(key)
            return
        self._repeats += 1
        lines.add(line)

    def _drop(self, item: Relation | Index) -> None:
        """Note a dropped declaration of a named table: references to it are not known to be unresolved."""
        if self._named is None:
            self._named = set()
            for _, kept in self.items:
                self._named.add(name_keys(kept.table if isinstance(kept, Index) else kept.name))
                if isinstance(kept, Relation):
                    self._named.update(name_keys(key.target) for key in kept.foreign_keys)
                    self._named.update(map(name_keys, kept.like_sources))
        if isinstance(item, Relation) and (item.kind != "alter" or item.columns):
            keys = name_keys(item.name)
            if keys in self._named:
                self._dropped.add(keys)

    def _tables(self) -> _Tables:
        """Resolve like ``add_sql_entities``: the first declaration per file wins, then ALTER adds columns."""
        tables = _Tables(self.dialects, self._plan)
        seen: set[tuple[str, str, tuple[str, ...]]] = set()
        relations = [(path, item) for path, item in self.items if isinstance(item, Relation)]
        for path, item in relations:
            keys = name_keys(item.name)
            if item.kind == "alter" or (path, item.kind, keys) in seen:
                continue
            seen.add((path, item.kind, keys))
            table = _Table("", path, item.kind, "")
            table.declare(_column_keys(item), tables, path)
            tables.setdefault(keys, []).append(table)
        _declare_added(tables, relations)
        return tables

    def _open_key(self, tables: _Tables, path: str, item: Relation, foreign_key: ForeignKey) -> bool:
        source, target = find_table(tables, path, item.name), find_table(tables, path, foreign_key.target)
        if source is None or name_keys(foreign_key.target) in self._dropped:
            return False
        if target is None:
            return True
        if len(foreign_key.columns) != len(foreign_key.target_columns) or name_keys(item.name) in self._dropped:
            return False
        pairs = zip(foreign_key.columns, foreign_key.target_columns, strict=True)
        return any(
            not source.has(left.key, tables, path) or not target.has(right.key, tables, path) for left, right in pairs
        )

    def _open_index(self, tables: _Tables, path: str, index: Index) -> bool:
        if name_keys(index.table) in self._dropped:
            return False
        table = find_table(tables, path, index.table)
        if table is None:
            return True
        return table.kind == "table" and any(not table.has(column.key, tables, path) for column in index.columns)


def add_sql_entities(rows: EntityRows, statements: list[tuple[str, Relation | Index]],
                     *, dialects: Mapping[str, frozenset[str]] | None = None, plan: SqlPlan | None = None) -> None:
    """Add declarations first, so that references depend on the order of a ``plan`` only."""
    tables = _Tables(dialects or {}, plan)
    relations = [(path, item) for path, item in statements if isinstance(item, Relation)]
    for path, item in relations:
        if item.kind == "alter":
            continue
        label = name_label(item.name)
        key = "\0".join(name_keys(item.name))
        node_id, created = rows.node(path, item.kind, item.name[-1].text, label, key, item.start, item.end)
        if not created:
            continue
        table = _Table(node_id, path, item.kind, label)
        tables.setdefault(name_keys(item.name), []).append(table)
        rows.edge(f"file:{path}", node_id, "defines", item.start)
        table.declare(_column_keys(item), tables, path)
        _add_columns(rows, path, item, table)
    _declare_added(tables, relations)
    for path, item in relations:
        if item.kind == "alter":
            table = find_table(tables, path, item.name)
            if table is None:
                rows.unresolved(path, item.start)
                continue
            if table.path != path:
                rows.edge(f"file:{path}", table.id, "alters", item.start)
            _add_columns(rows, path, item, table)
    for path, item in relations:
        if item.defaults and (table := find_table(tables, path, item.name)):
            add_default_edges(rows, tables, path, item.start, table, item.defaults)
        for foreign_key in item.foreign_keys:
            _add_foreign_key(rows, tables, path, item, foreign_key)
        for index in item.indexes:
            _add_index(rows, tables, path, index)
    for path, item in statements:
        if isinstance(item, Index):
            _add_index(rows, tables, path, item)


def _column_keys(item: Relation) -> list[str]:
    return [column.name.key for column in item.columns]


def _declare_added(tables: _Tables, relations: list[tuple[str, Relation]]) -> None:
    """Note the columns that ALTER adds, once all tables are known."""
    for path, item in relations:
        if item.kind == "alter" and item.columns and (table := find_table(tables, path, item.name)):
            table.declare(_column_keys(item), tables, path)


def _add_columns(rows: EntityRows, path: str, item: Relation, table: _Table) -> None:
    """Add one node per declared column, at the declaration that counts."""
    for column in item.columns:
        if table.columns[column.name.key].get(path) != "":
            continue
        label = f"{table.label}.{column.name.text}"
        key = f"{table.id}\0{column.name.key}"
        node_id, _ = rows.node(path, "column", column.name.text, label, key, column.start, column.end)
        table.columns[column.name.key][path] = node_id
        rows.edge(table.id, node_id, "contains", column.start)
        if table.path != path:
            rows.edge(f"file:{path}", node_id, "defines", column.start)


def _add_foreign_key(rows: EntityRows, tables: _Tables, path: str, item: Relation, foreign_key: Any) -> None:
    source, target = find_table(tables, path, item.name), find_table(tables, path, foreign_key.target)
    if source is None:
        return  # Already reported for the ALTER statement.
    if target is None:
        rows.unresolved(path, foreign_key.line)
        return
    rows.edge(source.id, target.id, "references", foreign_key.line)
    if len(foreign_key.columns) == len(foreign_key.target_columns):
        for left, right in zip(foreign_key.columns, foreign_key.target_columns, strict=True):
            left_id, right_id = source.column(left.key, tables, path), target.column(right.key, tables, path)
            if left_id and right_id:
                rows.edge(left_id, right_id, "references", foreign_key.line)
            else:
                rows.unresolved(path, foreign_key.line)


def _add_index(rows: EntityRows, tables: _Tables, path: str, index: Index) -> None:
    # Index names are only unique per table in some databases.
    label = f"{name_label(index.table)}.{index.name[-1].text}"
    key = "\0".join((*name_keys(index.table), "", *name_keys(index.name)))
    node_id, created = rows.node(path, "index", index.name[-1].text, label, key, index.start, index.end)
    if not created:
        return
    rows.edge(f"file:{path}", node_id, "defines", index.start)
    table = find_table(tables, path, index.table)
    for column in index.columns:
        if not table or not table.has(column.key, tables, path):
            # An index names a column even if the table declaration is outside the checkout.
            ref, _ = rows.node(
                path, "column_reference", column.text, f"{name_label(index.table)}.{column.text}",
                "\0".join((*name_keys(index.table), column.key)), index.start, index.end,
            )
            rows.edge(node_id, ref, "references", index.start)
    if table is None:
        rows.unresolved(path, index.start)
        return
    rows.edge(node_id, table.id, "indexes", index.start)
    for column in index.columns:
        if column_id := table.column(column.key, tables, path):
            rows.edge(node_id, column_id, "indexes", index.start)
        elif table.kind == "table":
            rows.unresolved(path, index.start)
