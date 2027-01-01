"""Strict reader for the versioned SQL plan document of a repository. Callers supply all text; no I/O happens here."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from .sql_plan import SqlDatabase, SqlPlan
from .sql_prerequisites import expand_prerequisites

SQL_PLAN_PATH = "octryx-sql-plan.json"
MAX_PLAN_CHARS = 1_000_000
MAX_DATABASES = 100
MAX_PLAN_PATHS = 10_000

_OPTIONS = frozenset({"default_schema", "prerequisite_header"})
_LISTED = _OPTIONS | {"baseline", "migrations"}
_POINTED = _OPTIONS | {"baseline", "pointer", "following"}
_TEXT_FIELDS = _OPTIONS | {"pointer"}


def load_sql_plan(text: str, files: Mapping[str, str]) -> SqlPlan:
    """Build the plan described by ``text`` and check it against ``files``.

    Any defect raises ``ValueError``. Messages never contain supplied data.
    """
    groups = _read_groups(text)
    try:
        plan = SqlPlan(tuple(_database(group, files) for group in groups))
        plan.validate(files)
    except ValueError:
        plan = None  # Raised below, so the original error and its path are not chained.
    if plan is None:
        raise ValueError("SQL plan has an empty database, an invalid default schema or an unusable or duplicate file")
    return _expand(plan, groups, files)


def _read_groups(text: str) -> list[dict[str, Any]]:
    if not isinstance(text, str):
        raise ValueError("SQL plan must be text")
    if len(text) > MAX_PLAN_CHARS:
        raise ValueError("SQL plan is too large")
    try:
        data = json.loads(text.removeprefix("\ufeff"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ValueError("SQL plan must be a JSON object without duplicate keys")
    if data.keys() != {"version", "databases"}:
        raise ValueError("SQL plan needs exactly the fields version and databases")
    if type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("unsupported SQL plan version")
    groups = data["databases"]
    if not isinstance(groups, list) or not groups:
        raise ValueError("SQL plan databases must be a non-empty list")
    if len(groups) > MAX_DATABASES:
        raise ValueError("SQL plan has too many databases")
    if not all(map(_is_group, groups)):
        raise ValueError("SQL plan database has invalid fields")
    values = (value for group in groups for key, value in group.items() if key not in _OPTIONS)
    if sum(len(value) if isinstance(value, list) else 1 for value in values) > MAX_PLAN_PATHS:
        raise ValueError("SQL plan has too many paths")
    return groups


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _is_group(group: object) -> bool:
    if not isinstance(group, dict) or not group.keys() <= (_POINTED if "pointer" in group else _LISTED):
        return False
    return all(isinstance(value, str if key in _TEXT_FIELDS else list) for key, value in group.items())


def _database(group: Mapping[str, Any], files: Mapping[str, str]) -> SqlDatabase:
    baseline, schema = tuple(group.get("baseline", ())), group.get("default_schema")
    if "pointer" not in group:
        migrations = tuple(group.get("migrations", ()))
        return SqlDatabase(baseline=baseline, migrations=migrations, default_schema=schema)
    following = tuple(group.get("following", ()))
    return SqlDatabase.from_pointer(
        baseline=baseline, pointer=group["pointer"], files=files, following=following, default_schema=schema
    )


def _expand(plan: SqlPlan, groups: list[dict[str, Any]], files: Mapping[str, str]) -> SqlPlan:
    """Add stated prerequisites where a group asks for them. The new plan checks files across all groups again."""
    if not any("prerequisite_header" in group for group in groups):
        return plan
    spare = MAX_PLAN_PATHS - sum(len(item.baseline) + len(item.migrations) for item in plan.databases)
    databases = []
    for group, database in zip(groups, plan.databases, strict=True):
        if "prerequisite_header" in group:
            header, declared = group["prerequisite_header"], database.migrations
            migrations = expand_prerequisites(header, database.baseline, declared, files, max_added=spare)
            spare -= len(migrations) - len(declared)
            database = replace(database, migrations=migrations)
        databases.append(database)
    return SqlPlan(tuple(databases))


__all__ = ["MAX_DATABASES", "MAX_PLAN_CHARS", "MAX_PLAN_PATHS", "SQL_PLAN_PATH", "load_sql_plan"]
