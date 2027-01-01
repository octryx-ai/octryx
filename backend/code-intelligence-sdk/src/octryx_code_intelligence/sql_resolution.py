"""Declared SQL tables and columns, and which files may refer to them."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .sql_ddl import name_keys
from .sql_scope import is_uncertain

if TYPE_CHECKING:
    from .entity_rows import EntityRows
    from .sql_plan import SqlPlan
    from .sql_tokens import Name


class Tables(dict[tuple[str, ...], list["Table"]]):
    """Keep dialect and plan boundaries identical for the graph and the unresolved-site counter."""

    def __init__(self, dialects: Mapping[str, frozenset[str]], plan: SqlPlan | None = None) -> None:
        super().__init__()
        self.dialects = dialects
        self._plan = plan

    def visible(self, source: str, target: str) -> bool:
        """Tell whether ``source`` may use declarations of ``target``. Without a plan, every file may."""
        return self._plan is None or self._plan.visible(source, target)


@dataclass(slots=True)
class Table:
    id: str
    path: str
    kind: str
    label: str
    # Each column keeps the earliest declaration per dialect. Empty ids are used while counting.
    columns: dict[str, dict[str, str]] = field(default_factory=dict)

    def declare(self, keys: Iterable[str], tables: Tables, path: str) -> None:
        dialect = _dialect(tables, path)
        for key in keys:
            origins = self.columns.setdefault(key, {})
            if self.path in origins:
                continue
            previous = next((p for p in origins if _dialect(tables, p) == dialect), None)
            if previous is not None:
                if tables.visible(path, previous):
                    continue
                del origins[previous]
            origins[path] = ""

    def column(self, key: str, tables: Tables, path: str) -> str | None:
        origins = self.columns.get(key, {})
        dialect = _dialect(tables, path)
        eligible = [p for p in origins if tables.visible(path, p)
                    and (p == self.path or not dialect or _dialect(tables, p) in (None, dialect))]
        if path in eligible:
            return origins[path]
        return origins[eligible[0]] if len(eligible) == 1 else None

    def has(self, key: str, tables: Tables, path: str) -> bool:
        return self.column(key, tables, path) is not None


def _dialect(tables: Tables, path: str) -> str | None:
    labels = tables.dialects.get(path, ())
    return next(iter(labels)) if len(labels) == 1 else None


def add_default_edges(rows: EntityRows, tables: Tables, path: str, line: int, table: Table, columns: Name) -> None:
    for column in columns:
        if target := table.column(column.key, tables, path):
            rows.edge(f"file:{path}", target, "references", line)
        else:
            rows.unresolved(path, line)


__all__ = ["Table", "Tables"]


def find_table(tables: Mapping[tuple[str, ...], list[Table]], path: str, name: Name) -> Table | None:
    """Match the complete written name. A schema is never assumed and an ambiguous name stays open."""
    return match_table(tables, path, name_keys(name))


def match_table(tables: Mapping[tuple[str, ...], list[Table]], path: str, keys: tuple[str, ...]) -> Table | None:
    matches = tables.get(keys, [])
    if isinstance(tables, Tables):
        # Hidden tables must neither match nor make a name ambiguous or uncertain.
        matches = [table for table in matches if tables.visible(path, table.path)]
    local = [table for table in matches if table.path == path]
    if local:
        return local[0] if len(local) == 1 else None
    if isinstance(tables, Tables):
        if is_uncertain(tables.dialects, path, keys, [table.path for table in matches]):
            return None
        source = tables.dialects.get(path, frozenset())
        if len(source) == 1:
            labels = tables.dialects
            compatible = [t for t in matches if len(labels.get(t.path, ())) != 1 or labels[t.path] == source]
            # An exclusion must not turn an unlabelled or mixed candidate into a positive match.
            if len(compatible) == 1 and len(matches) > 1 and labels.get(compatible[0].path) != source:
                return None
            matches = compatible
    return matches[0] if len(matches) == 1 else None
