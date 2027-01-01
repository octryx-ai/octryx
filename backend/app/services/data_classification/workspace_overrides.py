"""Stricter-only Workspace overrides of the classification rules (Classification → Workspaces)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..data_policy_contract import DATA_POLICY_CONFIG_KEY
from .override_shape import ACCESS_ORDER, OVERRIDES_FIELD, STRICT_SWITCHES, OverrideError, shape_checked
from .policy_matrix import level_rules
from .policy_rules import LevelRules
from .workspace_section import write_data_policy_section

ERROR_OVERRIDE_LOOSER = "classification_override_looser"
ERROR_LEVEL_MISSING = "classification_override_level_missing"


def stored_overrides(config: Any) -> dict[str, Any]:
    section = config.get(DATA_POLICY_CONFIG_KEY) if isinstance(config, Mapping) else None
    overrides = section.get(OVERRIDES_FIELD) if isinstance(section, Mapping) else None
    return dict(overrides) if isinstance(overrides, Mapping) else {}


def checked_overrides(raw: Any, rules: LevelRules) -> dict[str, Any]:
    overrides = shape_checked(raw)
    kept: dict[str, Any] = {}
    for key, value in overrides.items():
        path = f"{OVERRIDES_FIELD}.{key}"
        if key in STRICT_SWITCHES:
            level_value = getattr(rules, key)
            if value == level_value:
                continue
            if value != STRICT_SWITCHES[key]:
                raise OverrideError(ERROR_OVERRIDE_LOOSER, path, f"the level already sets {key} to {level_value}")
            kept[key] = value
        elif key == "connectors":
            stricter = {}
            for family, access in value.items():
                level_access = rules.connector_access(family)
                if ACCESS_ORDER[access] > ACCESS_ORDER[level_access]:
                    raise OverrideError(ERROR_OVERRIDE_LOOSER, f"{path}.{family}",
                                        f"the level allows only {level_access} for {family}")
                if access != level_access:
                    stricter[family] = access
            if stricter:
                kept[key] = stricter
        else:
            level_days = rules.transcript_retention_days
            if level_days is not None and value > level_days:
                raise OverrideError(ERROR_OVERRIDE_LOOSER, path, f"the level keeps transcripts {level_days} days")
            if value != level_days:
                kept[key] = value
    return kept


def apply_overrides(rules: LevelRules, overrides: Mapping[str, Any]) -> LevelRules:
    if not overrides:
        return rules
    values: dict[str, Any] = {}
    for key, strict in STRICT_SWITCHES.items():
        if overrides.get(key) == strict:
            values[key] = strict
    if isinstance(overrides.get("connectors"), Mapping):
        connectors = dict(rules.connectors)
        for family, access in overrides["connectors"].items():
            if access in ACCESS_ORDER and ACCESS_ORDER[access] < ACCESS_ORDER[rules.connector_access(family)]:
                connectors[family] = access
        values["connectors"] = connectors
    days = overrides.get("transcript_retention_days")
    if type(days) is int and (rules.transcript_retention_days is None or days < rules.transcript_retention_days):
        values["transcript_retention_days"] = days
    return replace(rules, **values) if values else rules


async def workspace_level_rules(db: AsyncSession, config: Any, level: str) -> LevelRules:
    return apply_overrides(await level_rules(db, level), stored_overrides(config))


async def workspace_rules_by_id(db: AsyncSession, workspace_id: str | None, level: str) -> LevelRules:
    from sqlalchemy import select

    from ...models import Project

    config = None
    if workspace_id:
        config = (await db.execute(select(Project.config).where(Project.id == workspace_id))).scalar_one_or_none()
    return await workspace_level_rules(db, config, level)


WORKSPACE_OVERRIDES_AUDIT_ACTION = "admin.data_classification.workspace_overrides_updated"


async def set_workspace_overrides(db: AsyncSession, *, project: Any, overrides: Any, actor_id: str) -> dict[str, Any]:
    from ...models import AuditLog
    from ..data_policy_contract import declared_classification

    config = project.config if isinstance(project.config, Mapping) else {}
    stored = config.get(DATA_POLICY_CONFIG_KEY)
    section = dict(stored) if isinstance(stored, Mapping) else {}
    level = declared_classification(section)
    if not level:
        raise OverrideError(ERROR_LEVEL_MISSING, OVERRIDES_FIELD, "the Workspace has no level")
    before = stored_overrides(config)
    kept = checked_overrides(overrides, await level_rules(db, level))
    section[OVERRIDES_FIELD] = kept  # always sent: the config merge is one level deep, so {} clears the overrides
    await write_data_policy_section(db, project=project, section=section, actor_id=actor_id)
    db.add(AuditLog(user_id=actor_id, action=WORKSPACE_OVERRIDES_AUDIT_ACTION, resource_type="workspace",
                    resource_id=project.id, details={"level": level, "before": before, "after": kept}))
    await db.flush()
    return kept


__all__ = [
    "ERROR_OVERRIDE_LOOSER",
    "WORKSPACE_OVERRIDES_AUDIT_ACTION",
    "set_workspace_overrides",
    "OVERRIDES_FIELD",
    "STRICT_SWITCHES",
    "OverrideError",
    "apply_overrides",
    "checked_overrides",
    "shape_checked",
    "stored_overrides",
    "workspace_level_rules",
    "workspace_rules_by_id",
]
