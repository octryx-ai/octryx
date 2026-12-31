"""Attach DDL text from outside a repository to the baseline of one planned database.

Callers are authorized to use the text and supply it in memory; no I/O happens here. Nothing is executed,
and the text only counts as declarations that exist before the first migration.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace

from .resource_paths import canonical_path
from .resources import MAX_SQL_CHARS, MAX_TOTAL_CHARS
from .sql_ddl import Relation, read_ddl
from .sql_dialects import dialect_labels
from .sql_manifest import MAX_PLAN_PATHS
from .sql_plan import SqlPlan

EXTERNAL_SQL_ROOT = "_external_sql"
MAX_BINDINGS = 100

_SOURCE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
_DIALECTS = ("sqlserver", "postgres")


@dataclass(frozen=True, slots=True)
class SchemaBinding:
    """Bind the external text named ``source`` to the database that lists the file ``anchor``."""

    source: str
    anchor: str
    dialect: str

    def __post_init__(self) -> None:
        if not isinstance(self.source, str) or not _SOURCE.fullmatch(self.source):
            raise ValueError("external schema source must be a simple ASCII identifier")
        if not isinstance(self.anchor, str) or canonical_path(self.anchor) != self.anchor:
            raise ValueError("external schema anchor must be a canonical repository-relative path")
        if not self.anchor.lower().endswith(".sql"):
            raise ValueError("external schema anchor must be a .sql file")
        if self.dialect not in _DIALECTS:
            raise ValueError("external schema dialect must be sqlserver or postgres")
        # The virtual file name is read for dialect hints like any other path.
        if dialect_labels(_virtual_path(self)) != {self.dialect}:
            raise ValueError("external schema source names another SQL dialect")


def bind_schemas(
    files: Mapping[str, str], plan: SqlPlan, bindings: tuple[SchemaBinding, ...], sources: Mapping[str, str]
) -> tuple[SqlPlan, dict[str, str]]:
    """Return the plan with the bound sources in its baselines, and only the texts of the new virtual files.

    Any defect raises ``ValueError``. Messages never contain supplied data.
    """
    if not isinstance(plan, SqlPlan):
        raise ValueError("external schemas need a SQL plan")
    if not isinstance(bindings, tuple) or not all(isinstance(item, SchemaBinding) for item in bindings):
        raise ValueError("expected a tuple of external schema bindings")
    if len(bindings) > MAX_BINDINGS:
        raise ValueError("too many external schemas")
    # Names that differ only in case would be the same file on some systems.
    if len({item.source.casefold() for item in bindings}) != len(bindings):
        raise ValueError("duplicate external schema source")
    if not isinstance(files, Mapping) or not isinstance(sources, Mapping):
        raise ValueError("expected file and schema mappings")
    if len(sources) != len(bindings) or set(sources) != {item.source for item in bindings}:
        raise ValueError("external schema sources must match the bindings exactly")
    if not bindings:
        return plan, {}

    owners = {
        path: number for number, item in enumerate(plan.databases) for path in (*item.baseline, *item.migrations)
    }
    if len(owners) + len(bindings) > MAX_PLAN_PATHS:
        raise ValueError("too many SQL plan paths with external schemas")
    _check_files(files, owners)
    attached = _attach(plan, owners, bindings)
    _check_sources(bindings, sources, MAX_TOTAL_CHARS - sum(len(files[path]) for path in owners))

    databases = tuple(
        replace(database, baseline=(*database.baseline, *map(_virtual_path, attached[number])),
                dialect=attached[number][0].dialect) if number in attached else database
        for number, database in enumerate(plan.databases)
    )
    return SqlPlan(databases), {_virtual_path(item): sources[item.source] for item in bindings}


def _virtual_path(binding: SchemaBinding) -> str:
    return f"{EXTERNAL_SQL_ROOT}/{binding.dialect}/{binding.source}.sql"


def _check_files(files: Mapping[str, str], owners: Mapping[str, int]) -> None:
    """Require every planned file once, and no file in the virtual folder, under any spelling of the paths."""
    if not all(isinstance(files.get(path), str) for path in owners):
        raise ValueError("a planned SQL file is missing or not text")
    for original in files:
        path = canonical_path(original)
        if path is None:
            continue  # Scans skip such paths.
        if path.partition("/")[0].casefold() == EXTERNAL_SQL_ROOT:
            raise ValueError("a file uses the reserved folder of external schemas")
        if path != original and path in owners:
            raise ValueError("a planned SQL file has an ambiguous path")


def _attach(
    plan: SqlPlan, owners: Mapping[str, int], bindings: tuple[SchemaBinding, ...]
) -> dict[int, list[SchemaBinding]]:
    """Group the bindings by database. Every stated dialect of a database must agree."""
    attached: dict[int, list[SchemaBinding]] = {}
    for item in bindings:
        if item.anchor not in owners:
            raise ValueError("external schema anchor is not a planned SQL file")
        attached.setdefault(owners[item.anchor], []).append(item)
    for number, items in attached.items():
        database = plan.databases[number]
        labels = {item.dialect for item in items}
        if database.dialect:
            labels.add(database.dialect)
        if database.default_schema is not None:
            labels.add("postgres")
        for path in (*database.baseline, *database.migrations):
            labels |= dialect_labels(path)
        if len(labels) != 1:
            raise ValueError("external schema dialect conflicts with its database")
    return attached


def _check_sources(bindings: tuple[SchemaBinding, ...], sources: Mapping[str, str], remaining: int) -> None:
    """Check all sizes before any text is parsed."""
    for item in bindings:
        text = sources[item.source]
        if not isinstance(text, str) or not text.removeprefix("\ufeff").strip():
            raise ValueError("external schema must be non-blank text")
        if not text.isascii() and re.search(r"[\ud800-\udfff]", text):
            raise ValueError("invalid Unicode in schema text")
        remaining -= len(text)
        if len(text) > MAX_SQL_CHARS or remaining < 0:
            raise ValueError("external schema is too large")
    for item in bindings:
        if not _declares_relation(sources[item.source], item.dialect):
            raise ValueError("external schema declares no table or view")


def _declares_relation(text: str, dialect: str) -> bool:
    """Tell whether a table or view is declared. Tables in DO blocks do not count: they may never be created."""
    return any(
        isinstance(item, Relation) and item.kind in ("table", "view") and not item.in_block
        for item in read_ddl(text.removeprefix("\ufeff"), sqlserver=dialect == "sqlserver")
    )


__all__ = ["EXTERNAL_SQL_ROOT", "MAX_BINDINGS", "SchemaBinding", "bind_schemas"]
