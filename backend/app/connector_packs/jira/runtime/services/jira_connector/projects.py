"""The Jira projects a connection's configuration allows, read the same way by every consumer."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def allowed_project_keys(raw: object) -> list[str] | None:
    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    if not isinstance(raw, list):
        return None
    return [str(key).strip().upper() for key in raw if str(key).strip()] or None


def allowed_projects_of(config: Mapping[str, Any]) -> list[str] | None:
    return allowed_project_keys(config.get("jira_allowed_projects"))


__all__ = ["allowed_project_keys", "allowed_projects_of"]
