"""Which pull requests an agent check applies to: its repositories (none = every one) and path globs (none = every
changed file)."""

from __future__ import annotations

import fnmatch
from typing import Any

from ..check_proposal_store.rules import CheckProposalRefusedError
from ..repository_identity import PROVIDERS

MAX_ENTRIES = 50
MAX_ENTRY = 200


def _texts(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_ENTRIES or not all(
            isinstance(item, str) and 0 < len(item.strip()) <= MAX_ENTRY for item in value):
        raise CheckProposalRefusedError("invalid_scope", f"The scope's {field} are a list of up to {MAX_ENTRIES} "
                                        "entries; instead name each one, or leave the list empty for all.", 422)
    return sorted({item.strip() for item in value})


def normalized(value: Any) -> dict[str, list[str]]:
    scope = value if isinstance(value, dict) else {}
    return {"repositories": _texts(scope.get("repositories"), "repositories"),
            "paths": _texts(scope.get("paths"), "paths")}


def _repository_path(value: str) -> str:
    provider, separator, rest = str(value or "").strip().partition(":")
    text = rest if separator and provider.lower() in PROVIDERS else str(value or "")
    return text.strip().strip("/").lower()


def repository_matches(scope: dict[str, Any], repository: str) -> bool:
    wanted = [_repository_path(item) for item in scope.get("repositories") or []]
    if not wanted:
        return True
    found = _repository_path(repository)
    return any(item in (found, found.rsplit("/", 1)[-1]) or found.endswith(f"/{item}") for item in wanted)


def matched_paths(scope: dict[str, Any], paths: list[str]) -> list[str]:
    globs = list(scope.get("paths") or [])
    if not globs:
        return list(paths)
    return [path for path in paths if any(fnmatch.fnmatchcase(path, glob) for glob in globs)]


__all__ = ["matched_paths", "normalized", "repository_matches"]
