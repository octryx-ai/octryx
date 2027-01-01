"""The stored ``data_policy`` section of a Workspace: its checked form and its one write."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ..data_policy_contract import (
    DATA_POLICY_CLASSIFICATION_CLEARED_FIELD,
    DATA_POLICY_CLASSIFICATION_FIELD,
    DATA_POLICY_CONFIG_KEY,
    normalized_classification,
)
from ..workspace_config.store import write_config_section
from .levels import level_registry
from .override_shape import OVERRIDES_FIELD, OverrideError, shape_checked


def normalize_data_policy_section(value: Any) -> dict[str, Any]:
    section = dict(value) if isinstance(value, dict) else {}
    if OVERRIDES_FIELD in section:
        # Stricter-only Workspace overrides: the shape here, "stricter than the level" on write.
        try:
            section[OVERRIDES_FIELD] = shape_checked(section[OVERRIDES_FIELD])
        except OverrideError as error:
            raise HTTPException(
                status_code=400, detail=f"{DATA_POLICY_CONFIG_KEY}.{error.path}: {error.code}"
            ) from None
    classification = normalized_classification(section.get(DATA_POLICY_CLASSIFICATION_FIELD))
    if not classification:
        # A stored section never holds an empty classification, so a present-but-empty field is this
        # patch clearing it: recorded explicitly, so no automatic default ever refills it.
        if DATA_POLICY_CLASSIFICATION_FIELD in section:
            section[DATA_POLICY_CLASSIFICATION_CLEARED_FIELD] = True
        section.pop(DATA_POLICY_CLASSIFICATION_FIELD, None)
        return section
    if classification not in level_registry():
        raise HTTPException(
            status_code=400,
            detail=(
                f"{DATA_POLICY_CONFIG_KEY}.{DATA_POLICY_CLASSIFICATION_FIELD} must be one of: "
                + ", ".join(level_registry().order)
            ),
        )
    section[DATA_POLICY_CLASSIFICATION_FIELD] = classification
    section.pop(DATA_POLICY_CLASSIFICATION_CLEARED_FIELD, None)
    return section


async def write_data_policy_section(
    db: AsyncSession, *, project: Project, section: Mapping[str, Any], actor_id: str
) -> None:
    # Merged over the stored section and audited; never commits.
    await write_config_section(
        db, project=project, key=DATA_POLICY_CONFIG_KEY, value=section, actor_user_id=actor_id,
        normalize=normalize_data_policy_section,
    )


__all__ = ["normalize_data_policy_section", "write_data_policy_section"]
