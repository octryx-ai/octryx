"""Explicit order of SQL files per database. Purely lexical: nothing is inferred from names or folders."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from .resource_paths import canonical_path, join_path, parent_directory
from .sql_dialects import dialect_labels
from .sql_scope import read_default_schema

_FILE_NAME = re.compile(r"\w[\w.-]*")


@dataclass(frozen=True, slots=True)
class SqlDatabase:
    """The files of one database. Any malformed entry raises ``ValueError`` instead of being ignored.

    ``baseline`` files form one unordered group. ``migrations`` run after it in the given order.
    ``default_schema`` states the PostgreSQL schema of unqualified names until a file changes its search path.
    It is read like an unquoted name, so its case is ignored. Without it such names stay as written.
    """

    baseline: tuple[str, ...] = ()
    migrations: tuple[str, ...] = ()
    default_schema: str | None = None
    dialect: str | None = None

    def __post_init__(self) -> None:
        for paths in (self.baseline, self.migrations):
            if not isinstance(paths, tuple) or not all(map(_is_sql_path, paths)):
                raise ValueError("expected a tuple of canonical repository-relative .sql paths")
        paths = (*self.baseline, *self.migrations)
        if not paths:
            raise ValueError("a SQL database needs at least one file")
        if len(set(paths)) != len(paths):
            raise ValueError("duplicate path in a SQL database")
        if self.dialect is not None:
            if self.dialect not in ("postgres", "sqlserver") or (self.default_schema and self.dialect != "postgres"):
                raise ValueError("invalid database dialect")
            if any(dialect_labels(path) - {self.dialect} for path in paths):
                raise ValueError("database dialect conflicts with its SQL files")
        if self.default_schema is not None:
            read_default_schema(self.default_schema)

    @classmethod
    def from_pointer(
        cls,
        *,
        baseline: tuple[str, ...],
        pointer: str,
        files: Mapping[str, str],
        following: tuple[str, ...] = (),
        default_schema: str | None = None,
    ) -> SqlDatabase:
        """Read the first migration from ``pointer``, a text file that holds only the name of a sibling file.

        ``following`` lists later migrations in order. ``SqlPlan.validate`` checks that the other files exist.
        """
        if not _is_canonical(pointer):
            raise ValueError("SQL pointer must be a canonical repository-relative path")
        if not isinstance(following, tuple):
            raise ValueError("expected a tuple of following migrations")
        name = _text(files, pointer).removeprefix("\ufeff").strip()
        if not _FILE_NAME.fullmatch(name):
            raise ValueError("SQL pointer must contain a single file name")
        migration = join_path(parent_directory(pointer), name)
        if not _is_sql_path(migration) or migration == pointer:
            raise ValueError("SQL pointer must name a .sql file")
        _text(files, migration)
        return cls(baseline=baseline, migrations=(migration, *following), default_schema=default_schema)


class _VisibilityIndex:
    """Derived state is excluded from the serializable plan fields."""

    __slots__ = ("_steps",)
    _steps: Mapping[str, tuple[int, int]]


@dataclass(frozen=True, slots=True)
class SqlPlan(_VisibilityIndex):
    """Databases that do not share files. SQL files outside the plan form a separate group."""

    databases: tuple[SqlDatabase, ...]

    def __reduce__(self):
        return SqlPlan, (self.databases,)

    def __post_init__(self) -> None:
        if not isinstance(self.databases, tuple) or not all(isinstance(item, SqlDatabase) for item in self.databases):
            raise ValueError("expected a tuple of SQL databases")
        if not self.databases:
            raise ValueError("a SQL plan needs at least one database")
        steps: dict[str, tuple[int, int]] = {}
        for number, database in enumerate(self.databases):
            own = dict.fromkeys(database.baseline, (number, 0))
            own.update((path, (number, step)) for step, path in enumerate(database.migrations, 1))
            if not steps.keys().isdisjoint(own):
                raise ValueError("a SQL file belongs to more than one database")
            steps.update(own)
        object.__setattr__(self, "_steps", MappingProxyType(steps))

    def validate(self, files: Mapping[str, str]) -> None:
        """Raise ``ValueError`` unless ``files`` holds text for every listed path."""
        for path in self._steps:
            _text(files, path)

    def select_sql(self, files: Mapping[str, str]) -> dict[str, str]:
        """Select only the SQL inputs of this plan, in plan order, or fail if any are missing."""
        return {path: _text(files, path) for path in self._steps}

    def includes(self, path: str) -> bool:
        """Whether the file belongs to a declared baseline or migration sequence."""
        return path in self._steps

    def dialect(self, path: str) -> str | None:
        """An explicit dialect applies to every script, including paths without a dialect label."""
        step = self._steps.get(path)
        return None if step is None else self.databases[step[0]].dialect

    def default_schema(self, path: str) -> str | None:
        """Return the schema stated for the database of ``path``, or None if none is stated or it is not listed."""
        step = self._steps.get(path)
        return None if step is None else self.databases[step[0]].default_schema

    def visible(self, source_path: str, target_path: str) -> bool:
        """Return whether SQL in ``source_path`` may refer to declarations in ``target_path``.

        Paths must be canonical. Any path that is not listed counts as outside the plan.
        """
        source, target = self._steps.get(source_path), self._steps.get(target_path)
        if source is None or target is None:
            return source is target
        return source[0] == target[0] and target[1] <= source[1]


def _is_canonical(path: object) -> bool:
    return isinstance(path, str) and canonical_path(path) == path


def _is_sql_path(path: object) -> bool:
    return _is_canonical(path) and path.lower().endswith(".sql")


def _text(files: Mapping[str, str], path: str) -> str:
    text = files.get(path)
    if not isinstance(text, str):
        raise ValueError(f"missing or non-text file: {path}")
    return text


__all__ = ["SqlDatabase", "SqlPlan"]
