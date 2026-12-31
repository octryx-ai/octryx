"""The project roles a stored grant gives: direct, by group, or by a Workspace's rule for a platform role."""

from __future__ import annotations

DEFAULT_PROJECT_ACCESS_ROLE = "member"
PROJECT_ROLE_ACCESS_CONFIG_KEY = "role_access_assignments"


def normalized_role(value: str | None) -> str | None:
    return (str(value).strip().lower() or None) if value else None


def _normalized_roles(value: object | None) -> list[str]:
    if value is None:
        return []
    values = value if isinstance(value, (list, tuple, set)) else [value]
    roles = (normalized_role(str(item)) for item in values if item is not None)
    return list(dict.fromkeys(role for role in roles if role))


def granted_roles(raw_roles: object | None, fallback_role: str | None = None) -> list[str]:
    if roles := _normalized_roles(raw_roles):
        return roles
    # Roles were named and none is usable: the default, never the grant's possibly stronger primary role.
    unusable = isinstance(raw_roles, (list, tuple, set)) and len(raw_roles) > 0
    return [fallback_role] if fallback_role and not unusable else [DEFAULT_PROJECT_ACCESS_ROLE]


def merged_roles(current: list[str], extra: list[str]) -> list[str]:
    return [*current, *(role for role in dict.fromkeys(extra) if role not in current)]


def roles_by_rule(config: object, user_roles: set[str], role_names: dict[str, str]) -> list[str]:
    assignments = config.get(PROJECT_ROLE_ACCESS_CONFIG_KEY) if isinstance(config, dict) else None
    if not isinstance(assignments, list):
        return []
    granted: list[str] = []
    for item in assignments:
        if not isinstance(item, dict):
            continue
        # The role id wins over the name stored beside it: a role may have been renamed since.
        role_id = str(item.get("role_id") or "").strip()
        role_name = role_names.get(role_id, normalized_role(item.get("role") or ""))
        if role_name and role_name in user_roles:
            granted = merged_roles(granted, granted_roles(item.get("project_roles")))
    return granted


__all__ = [
    "DEFAULT_PROJECT_ACCESS_ROLE", "PROJECT_ROLE_ACCESS_CONFIG_KEY", "granted_roles", "merged_roles",
    "normalized_role", "roles_by_rule",
]
