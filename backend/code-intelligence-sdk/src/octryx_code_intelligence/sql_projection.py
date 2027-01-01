"""Resolve creation-time dependencies in a declared PostgreSQL migration order."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field

from .entity_rows import EntityRows
from .sql_catalog_guard import baseline_initializers, catalog_fallbacks
from .sql_ddl import Column, Index, Name, Relation
from .sql_guards import guarded_creates
from .sql_invalidations import invalidations
from .sql_plan import SqlPlan
from .sql_scope import is_uncertain


def _key(name: Name) -> tuple[str, ...]:
    return tuple(part.key for part in name)


@dataclass
class _Definition:
    path: str
    item: Relation
    retired: bool = False
    columns: dict[str, Column] = field(default_factory=dict)

    def add(self, item: Relation) -> None:
        for column in item.columns:
            self.columns.setdefault(column.name.key, column)

    def identity(self) -> tuple[str, int, str]:
        return self.path, self.item.start, ".".join(part.text for part in self.item.name)


class Projection:
    """Copy column names at creation, without inheriting subsequent changes or data."""

    def __init__(self, budget: int):
        self._initializers: dict[str, set[tuple[int, str]]] = {}
        self._changes: dict[str, list[tuple[int, str, str | None]]] = {}
        self._guards: dict[str, set[int]] = {}
        self._catalog: dict[str, dict[int, tuple[str, ...]]] = {}
        self.remaining = budget
        self.incomplete = False
        self.missing: set[tuple[str, int]] = set()
        self.links: list[tuple[str, Relation, _Definition]] = []

    def read_guards(self, path: str, text: str, schema: str, on_limit) -> None:
        self._initializers[path] = baseline_initializers(text)
        self._changes[path] = sorted(invalidations(text), key=lambda change: change[0], reverse=True)
        self._guards[path] = guarded_creates(text, on_limit=on_limit)
        self._catalog[path] = catalog_fallbacks(text, schema, on_limit=on_limit)

    def _guarded(self, path: str, item: Relation) -> bool:
        if item.start in self._guards.get(path, ()):
            return True
        return self._catalog.get(path, {}).get(item.start) == _key(item.name)

    def prepare(
        self, items: list[tuple[str, Relation | Index]], plan: SqlPlan,
        dialects: Mapping[str, frozenset[str]], dropped: set[tuple[str, ...]],
    ) -> None:
        by_file: dict[str, list[Relation]] = defaultdict(list)
        for path, item in items:
            if isinstance(item, Relation):
                by_file[path].append(item)
        skipped = set()
        for db in plan.databases:
            if not db.default_schema:
                continue
            catalog: dict[tuple[str, ...], _Definition | None] = {}
            pending: list[Relation] = []
            active: dict[str, list[_Definition]] = defaultdict(list)
            for path in (*sorted(db.baseline), *db.migrations):
                if pending and db.migrations and path == db.migrations[0]:
                    for addition in pending:
                        target = catalog.get(_key(addition.name))
                        if target:
                            target.add(addition)
                    pending.clear()
                if dialects.get(path, frozenset()) - {"postgres"}:
                    continue
                changes = self._changes.get(path, [])
                for item in sorted(by_file[path], key=lambda r: r.start):
                    _advance(changes, item.start, active)
                    key = _key(item.name)
                    previous = catalog.get(key)
                    if item.kind == "alter":
                        if previous and len(key) > 1 and not is_uncertain(dialects, path, key, [previous.path]):
                            previous.add(item)
                        elif len(key) > 1 and path in db.baseline:
                            pending.append(item)
                        continue
                    if (
                        previous
                        and len(key) == 2
                        and item.kind == "table"
                        and self._guarded(path, item)
                        and not previous.retired
                        and (previous.path == path or not plan.visible(previous.path, path))
                        and not is_uncertain(dialects, path, key, [previous.path])
                    ):
                        # A later fallback cannot replace an existing declaration.
                        self.links.append((path, item, previous))
                        skipped.add(id(item))
                        continue
                    if key in catalog or item.kind != "table":
                        catalog[key] = None
                        continue
                    current = _Definition(path, item)
                    current.add(item)
                    for name in item.like_sources:
                        source_key = _key(name)
                        if source_key in dropped:
                            dropped.add(key)
                            continue
                        source = catalog.get(source_key)
                        if (not source or len(source_key) < 2 or source.retired
                                or is_uncertain(dialects, path, source_key, [source.path])
                                or (source.path != path and plan.visible(source.path, path))):
                            self.missing.add((path, item.start))
                            continue
                        if not self._copy(current, source):
                            dropped.add(key)
                        self.links.append((path, item, source))
                    # A conditional declaration cannot prove that a later fallback is redundant.
                    initializer = path in db.baseline and (item.start, key[-1]) in self._initializers.get(path, ())
                    if item.in_block and not initializer and item.start not in self._guards.get(path, ()):
                        catalog[key] = None
                    else:
                        catalog[key] = current
                        active[key[-1]].append(current)
                _advance(changes, None, active)
        items[:] = [(p, item) for p, item in items if id(item) not in skipped]

    def _copy(self, current: _Definition, source: _Definition) -> bool:
        if len(source.columns) > self.remaining:
            self.incomplete = True
            return False
        self.remaining -= len(source.columns)
        for key, column in source.columns.items():
            if key not in current.columns:
                copied = Column(column.name, current.item.start, current.item.start)
                current.item.columns.append(copied)
                current.columns[key] = copied
        return True

    def emit(self, rows: EntityRows) -> None:
        if self.incomplete:
            rows.warnings["SQL LIKE column limit reached"] = None
        if self.links:
            ids = {(n["path"], n["line_start"], n["qualified_name"]): n["id"]
                   for n in rows.nodes.values() if n["node_type"] == "table"}
            for path, item, source in self.links:
                target = ids.get(source.identity())
                label = ".".join(part.text for part in item.name)
                if target:
                    rows.edge(ids.get((path, item.start, label), f"file:{path}"), target, "references", item.start)
        for path, line in sorted(self.missing):
            rows.unresolved(path, line)


def _advance(changes, line, active):
    """A possible drop or rename makes a prior definition unsafe as a copy source."""
    while changes and (line is None or changes[-1][0] <= line):
        _, table, column = changes.pop()
        if table == "*":
            for definitions in active.values():
                for definition in definitions:
                    definition.retired = True
            active.clear()
        elif column is None:
            for definition in active.pop(table, ()):
                definition.retired = True
        else:
            for definition in active.get(table, ()):
                definition.columns.pop(column, None)
