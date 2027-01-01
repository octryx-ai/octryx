"""A service desk project marks incoming issues as external."""

from typing import Any

INCIDENT_TYPES = frozenset({"incident"})


def desk_projects(project: Any) -> set[str]:
    flows = dict(dict(project.config or {}).get("flows") or {}) if project is not None else {}
    sources = flows.get("sources")
    desk = sources.get("jsm") if isinstance(sources, dict) else None
    key = desk.get("project_key") if isinstance(desk, dict) else None
    return {str(key).upper()} if key else set()


def item_source(row: Any, desk: set[str]) -> tuple[str, bool]:
    external = str(row.source_project_key or "").upper() in desk
    return ("jsm" if external else "jira"), external
