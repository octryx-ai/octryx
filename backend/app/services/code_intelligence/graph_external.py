"""Read operator-supplied external graph inputs from one trusted registry outside every checkout."""
# The registry carries all text inline. It is never located by, or combined with, repository content.
# Errors never contain paths or supplied data, and never chain the original exception.

from __future__ import annotations

import hashlib
import json
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from octryx_code_intelligence.external_manifest import ExternalConfig, load_external_config

INPUTS_ENV = "OCTRYX_CODE_GRAPH_INPUTS"
MAX_REGISTRY_BYTES = 64 * 1024 * 1024

_ENTRY_KEYS = {"config", "profile", "schemas", "sql_plan"}


@dataclass(frozen=True, slots=True, repr=False)
class ExternalInputs:
    # Inputs of one repository. Only ``digest`` may be published; the default ``repr`` shows no content.

    config: ExternalConfig
    profile: str | None
    schemas: Mapping[str, str]
    sql_plan: str | None
    digest: str


def load_external_inputs(repository_id: str, repo_root: Path) -> ExternalInputs | None:
    # Return the inputs registered for exactly this id, or ``None`` if none are configured.
    # An unreadable or malformed registry raises ``ValueError`` for every repository.
    location = os.environ.get(INPUTS_ENV)
    if location is None:
        return None
    entry = _read_repositories(_read_registry(location, repo_root)).get(repository_id)
    return None if entry is None else _build_inputs(entry)


def _read_registry(location: str, repo_root: Path) -> str:
    try:
        text = _read_outside(Path(location), repo_root)
    except (OSError, RuntimeError, ValueError):
        text = None  # Raised below, so the original error and its path are not chained.
    if text is None:
        raise ValueError("external graph inputs must be a readable regular file outside the repository")
    return text


def _read_outside(path: Path, repo_root: Path) -> str | None:
    if not path.is_absolute() or path.is_symlink():
        return None
    resolved = path.resolve(strict=True)
    # Compare file identity, because one directory can have several spellings on some systems.
    if any(parent.samefile(repo_root) for parent in (*path.parents, *resolved.parents)):
        return None
    with open(resolved, "rb", opener=_open_directly) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            return None
        data = stream.read(MAX_REGISTRY_BYTES + 1)
    return data.decode("utf-8") if len(data) <= MAX_REGISTRY_BYTES else None


def _open_directly(path: str, flags: int) -> int:
    # Without O_NONBLOCK, opening a named pipe would wait for a writer.
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def _read_repositories(text: str) -> dict[str, dict[str, Any]]:
    data = _parse_object(text)
    if data is None or data.keys() != {"version", "repositories"}:
        raise ValueError("external graph inputs must be a JSON object with exactly version and repositories")
    if type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("unsupported external graph inputs version")
    repositories = data["repositories"]
    if not isinstance(repositories, dict) or not all(map(_is_entry, repositories.values())):
        raise ValueError("external graph inputs have a repository with missing, unknown or mistyped fields")
    return repositories


def _is_entry(entry: object) -> bool:
    return (
        isinstance(entry, dict)
        and entry.keys() == _ENTRY_KEYS
        and isinstance(entry["config"], dict)
        and isinstance(entry["profile"], str | None)
        and isinstance(entry["schemas"], dict)
        and all(isinstance(text, str) for text in entry["schemas"].values())
        and isinstance(entry["sql_plan"], dict | str | None)
    )


def _build_inputs(entry: dict[str, Any]) -> ExternalInputs:
    digest = hashlib.sha256(_canonical_json(entry).encode("ascii")).hexdigest()
    config = load_external_config(_canonical_json(entry["config"]))
    profile, schemas, plan = entry["profile"], entry["schemas"], entry["sql_plan"]
    if schemas.keys() != {item.source for item in config.schemas}:
        raise ValueError("external graph schema texts must match the configured sources exactly")
    # Configured profiles need an explicit choice; none is ever picked implicitly.
    if (config.profiles or profile is not None) and profile not in {item.name for item in config.profiles}:
        raise ValueError("external graph inputs must select one configured runtime profile")
    if isinstance(plan, dict):
        plan = _canonical_json(plan)
    elif plan is not None and _parse_object(plan) is None:
        raise ValueError("external SQL plan must be a JSON object without duplicate keys")
    return ExternalInputs(config, profile, MappingProxyType(dict(schemas)), plan, digest)


def _canonical_json(value: dict[str, Any]) -> str:
    try:
        text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (ValueError, RecursionError):
        text = None  # Raised below, so the original error and its data are not chained.
    if text is None:
        raise ValueError("external graph inputs contain an unsupported JSON value")
    return text


def _parse_object(text: str) -> dict[str, Any] | None:
    # Return the JSON object in ``text``, or ``None`` for anything else, including duplicate keys.
    try:
        data = json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _reject_constant(_name: str) -> None:
    raise ValueError("not a JSON number")


__all__ = ["INPUTS_ENV", "MAX_REGISTRY_BYTES", "ExternalInputs", "load_external_inputs"]
