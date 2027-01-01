"""Explain the unresolved SQL references of a plan, and the tables that each database lacks.

The sites are those that ``entity_report`` counts for the files of the plan. Rows hold paths, lines,
fixed words and identifier keys only, never SQL text or literals. A reason describes the declarations
that were read: ``missing_table`` means that none has the written name, not that no such table exists.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from . import entities
from .resources import index_files
from .sql_ddl import ForeignKey, Index, Name, Relation
from .sql_entities import SqlStatements, name_keys
from .sql_plan import SqlPlan
from .sql_resolution import Table, _dialect, find_table, match_table
from .sql_scope import is_uncertain

Keys = tuple[str, ...]
Site = tuple[str, int]
GapKind = Literal["alter", "foreign_key", "index", "like"]
GapSubject = Literal["table", "column"]
GapReason = Literal[
    "missing_table",  # No planned file declares the name.
    "missing_column",  # The table is known, but no declaration that was read has the column.
    "outside_visibility",  # Declared only later or in another database.
    "ambiguous",  # Several visible declarations fit.
    "uncertain_schema",  # A changed search path hides the schema of the name.
    "other_dialect",  # Visible declarations exist only in files of another SQL dialect.
    "unknown_columns",  # The column list is not fully known: a view, CREATE TABLE AS or an open LIKE.
    "unproven_source",  # A LIKE source is declared, but not certain to exist at that point.
]
_Cause = tuple[GapReason, list[str]]


class SqlGapsIncompleteError(ValueError):
    """An analysis limit was reached, so a complete report is not possible."""


@dataclass(frozen=True, slots=True)
class SqlGap:
    """One reason why a site is open. ``columns`` are those needed from ``table``, as far as they are known."""

    database: int  # Position in ``SqlPlan.databases``.
    path: str
    line: int
    kind: GapKind
    subject: GapSubject  # Whether the reason concerns the table or its columns.
    reason: GapReason
    table: Keys
    columns: Keys
    declared_in: Keys  # The files with the declarations that the reason refers to.


@dataclass(frozen=True, slots=True)
class MissingTable:
    """A table that sites of one database need but cannot see, with the columns they name."""

    database: int
    table: Keys
    reason: GapReason  # Either missing_table or outside_visibility.
    columns: Keys
    declared_in: Keys
    sites: tuple[Site, ...]


@dataclass(frozen=True, slots=True)
class SqlGapReport:
    """``sites`` are distinct. A site has at least one gap. ``missing_tables`` is ordered by database."""

    sites: tuple[Site, ...]
    gaps: tuple[SqlGap, ...]
    missing_tables: tuple[MissingTable, ...]

    @property
    def unresolved(self) -> int:
        return len(self.sites)


def sql_reference_gaps(files: Mapping[str, str], *, sql_plan: SqlPlan) -> SqlGapReport:
    """Explain every unresolved reference in the baseline and migration files of ``sql_plan``.

    SQL outside the plan is ignored. Raise ``ValueError`` if a listed file is missing or not text, and
    ``SqlGapsIncompleteError`` if a limit prevents a complete analysis.
    """
    statements = _read(files, sql_plan)
    count, incomplete = statements.unresolved()
    if incomplete:
        raise SqlGapsIncompleteError("SQL analysis limit reached")
    explainer = _Explainer(statements, sql_plan)
    explainer.run()
    report = explainer.report()
    if report.unresolved != count:
        raise RuntimeError("SQL gaps do not match the unresolved count")
    return report


def _read(files: Mapping[str, str], plan: SqlPlan) -> SqlStatements:
    """Read the planned files in the order and within the limits of ``entity_report``."""
    paths = plan.select_sql(files)
    index = index_files(files, [], priority=frozenset(paths))
    plan.validate(index)
    statements = SqlStatements(entities.MAX_ENTITIES, plan=plan)
    remaining = entities.MAX_TOTAL_CHARS
    for path in sorted(paths, key=lambda path: (len(index[path]), path)):
        text = index[path]
        if len(text) > min(remaining, entities.MAX_SQL_CHARS):
            raise SqlGapsIncompleteError(f"SQL size limit reached: {path}")
        remaining -= len(text)
        if not statements.read(path, text.removeprefix("\ufeff")):
            raise SqlGapsIncompleteError(f"SQL declaration limit reached: {path}")
    statements.projection.prepare(statements.items, plan, statements.dialects, statements._dropped)
    return statements


class _Explainer:
    """Use the decisions of ``SqlStatements`` and only add the reason for each open reference."""

    def __init__(self, statements: SqlStatements, plan: SqlPlan) -> None:
        self._statements = statements
        self._tables = statements._tables()
        self._relations = [(path, item) for path, item in statements.items if isinstance(item, Relation)]
        self._databases = {
            path: number
            for number, database in enumerate(plan.databases)
            for path in (*database.baseline, *database.migrations)
        }
        self._unknown = self._unknown_columns()
        # Columns are collected per gap, in the order in which the statements name them.
        self._gaps: dict[tuple[str, int, GapKind, GapSubject, GapReason, Keys, Keys], dict[str, None]] = {}

    def run(self) -> None:
        self._alters()
        self._likes()
        for path, item in self._statements.items:
            if isinstance(item, Index):
                self._index(path, item)
                continue
            for key in item.foreign_keys:
                self._foreign_key(path, item, key)
            for index in item.indexes:
                self._index(path, index)

    def report(self) -> SqlGapReport:
        gaps = [
            SqlGap(self._databases[path], path, line, kind, subject, reason, table, tuple(columns), declared)
            for (path, line, kind, subject, reason, table, declared), columns in self._gaps.items()
        ]
        gaps.sort(key=lambda gap: (gap.database, gap.path, gap.line, gap.kind, gap.table, gap.reason, gap.declared_in))
        sites = dict.fromkeys((gap.path, gap.line) for gap in gaps)
        return SqlGapReport(tuple(sites), tuple(gaps), _missing_tables(gaps))

    def _add(
        self, path: str, line: int, kind: GapKind, table: Keys, columns: Iterable[str], cause: _Cause,
        *, subject: GapSubject = "table",
    ) -> None:  # fmt: skip
        reason, declared = cause
        key = (path, line, kind, subject, reason, table, tuple(sorted(set(declared))))
        self._gaps.setdefault(key, {}).update(dict.fromkeys(columns))

    def _alters(self) -> None:
        needed: dict[tuple[str, Keys, int], dict[str, None]] = defaultdict(dict)
        for path, item in self._relations:
            if item.kind == "alter":
                added = {column.name.key for column in item.columns}
                names = [name.key for key in item.foreign_keys for name in key.columns if name.key not in added]
                names.extend(name_keys(item.defaults))
                if item.defaults:
                    self._columns(path, item.start, "alter", item.name, item.defaults)
                needed[path, name_keys(item.name), item.start].update(dict.fromkeys(names))
        for (path, keys), lines in self._statements._alters.items():
            if match_table(self._tables, path, keys) is None:
                cause = self._table_cause(path, keys)
                for line in lines:
                    self._add(path, line, "alter", keys, needed.get((path, keys, line), ()), cause)

    def _likes(self) -> None:
        projection = self._statements.projection
        resolved = {(id(item), name_keys(source.item.name)) for _, item, source in projection.links}
        starts: dict[tuple[str, Keys], int] = {}
        for path, item in self._relations:
            if item.kind != "alter":
                key = (path, name_keys(item.name))
                starts[key] = min(item.start, starts.get(key, item.start))
        for path, item in self._relations:
            if (path, item.start) not in projection.missing:
                continue
            for keys in map(name_keys, item.like_sources):
                if (id(item), keys) in resolved:
                    continue
                table = match_table(self._tables, path, keys)
                if table is None:
                    cause = self._table_cause(path, keys)
                elif table.path == path and starts[path, keys] > item.start:
                    cause = "outside_visibility", [path]
                else:
                    cause = "unproven_source", [table.path]
                self._add(path, item.start, "like", keys, (), cause)

    def _foreign_key(self, path: str, item: Relation, key: ForeignKey) -> None:
        if not self._statements._open_key(self._tables, path, item, key):
            return
        if find_table(self._tables, path, key.target) is None:
            self._absent(path, key.line, "foreign_key", key.target, key.target_columns)
            return
        self._columns(path, key.line, "foreign_key", item.name, key.columns)
        self._columns(path, key.line, "foreign_key", key.target, key.target_columns)

    def _index(self, path: str, index: Index) -> None:
        if not self._statements._open_index(self._tables, path, index):
            return
        if find_table(self._tables, path, index.table) is None:
            self._absent(path, index.start, "index", index.table, index.columns)
            return
        self._columns(path, index.start, "index", index.table, index.columns)

    def _absent(self, path: str, line: int, kind: GapKind, name: Name, columns: Name) -> None:
        keys = name_keys(name)
        self._add(path, line, kind, keys, name_keys(columns), self._table_cause(path, keys))

    def _columns(self, path: str, line: int, kind: GapKind, name: Name, columns: Name) -> None:
        """Add the columns that a known table lacks."""
        table, keys = find_table(self._tables, path, name), name_keys(name)
        if table is None:
            return
        for column in name_keys(columns):
            if not table.has(column, self._tables, path):
                cause = self._column_cause(path, table, keys, column)
                self._add(path, line, kind, keys, (column,), cause, subject="column")

    def _table_cause(self, path: str, keys: Keys) -> _Cause:
        """Tell why ``match_table`` finds no table. The checks keep its order."""
        declared = [table.path for table in self._tables.get(keys, [])]
        visible = [target for target in declared if self._tables.visible(path, target)]
        if path in visible:
            return "ambiguous", [path]
        if is_uncertain(self._tables.dialects, path, keys, visible):
            return "uncertain_schema", visible
        return self._hidden_cause(path, declared, visible) or ("missing_table", [])

    def _column_cause(self, path: str, table: Table, keys: Keys, column: str) -> _Cause:
        declared = list(table.columns.get(column, ()))
        visible = [target for target in declared if self._tables.visible(path, target)]
        if cause := self._hidden_cause(path, declared, visible):
            return cause
        unknown = (table.path, keys) in self._unknown
        return "unknown_columns" if unknown else "missing_column", [table.path]

    def _hidden_cause(self, path: str, declared: list[str], visible: list[str]) -> _Cause | None:
        """Tell why existing declarations do not count, or return None if there are none."""
        if not declared:
            return None
        if not visible:
            return "outside_visibility", declared
        source = _dialect(self._tables, path)
        if source and all(_dialect(self._tables, target) not in (None, source) for target in visible):
            return "other_dialect", visible
        return "ambiguous", visible

    def _unknown_columns(self) -> set[tuple[str, Keys]]:
        """Return the declarations whose column list was not read completely, including copies of them."""
        links = self._statements.projection.links
        copied = Counter(id(item) for _, item, _ in links)
        created = [(path, item) for path, item in self._relations if item.kind != "alter"]
        unknown = {
            id(item)
            for _, item in created
            if item.kind == "view" or not item.columns or copied[id(item)] < len(item.like_sources)
        }
        for _, item, source in links:  # The links of a source come before those of its copies.
            if id(source.item) in unknown:
                unknown.add(id(item))
        return {(path, name_keys(item.name)) for path, item in created if id(item) in unknown}


def _missing_tables(gaps: list[SqlGap]) -> tuple[MissingTable, ...]:
    """Merge the gaps of absent tables. A hidden column does not make its table missing."""
    groups: dict[tuple[int, Keys, GapReason], list[SqlGap]] = defaultdict(list)
    for gap in gaps:
        if gap.subject == "table" and gap.reason in ("missing_table", "outside_visibility"):
            groups[gap.database, gap.table, gap.reason].append(gap)
    return tuple(
        MissingTable(
            database,
            table,
            reason,
            tuple(sorted({column for gap in group for column in gap.columns})),
            tuple(sorted({path for gap in group for path in gap.declared_in})),
            tuple(dict.fromkeys((gap.path, gap.line) for gap in group)),
        )
        for (database, table, reason), group in sorted(groups.items(), key=lambda pair: pair[0])
    )


__all__ = ["MissingTable", "SqlGap", "SqlGapReport", "SqlGapsIncompleteError", "sql_reference_gaps"]
