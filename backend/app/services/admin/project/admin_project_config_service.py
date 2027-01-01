"""The admin write of any project config key: every section's owner rules on top of the Workspace config store."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project
from ...model_access.policy import MODEL_POLICY_CONFIG_KEY
from ...model_access.stored_types import StoredModelPolicy
from ...model_access.submitted_policy import ModelPolicyShapeError, submitted_model_policy
from ...tool_config.connection_fields import refused_connection_keys
from ...workspace_config.refusals import CODE_CONNECTION_KEY_REFUSED, config_field_refusal, connection_keys_refusal
from ...workspace_config.store import (
    get_project_config_payload,
    load_config_project,
    project_config_payload,
    write_project_config,
)
from ._admin_project_config_normalize import _normalize_project_config_value


async def merge_project_config(
    db: AsyncSession,
    *,
    project_id: str,
    patch: dict[str, Any],
    actor_user_id: str,
) -> dict[str, Any]:
    project = await load_config_project(db, project_id)
    await apply_project_config_patch(db, project=project, patch=patch, actor_user_id=actor_user_id)
    await db.commit()
    return project_config_payload(project)


async def apply_project_config_patch(
    db: AsyncSession,
    *,
    project: Project,
    patch: dict[str, Any],
    actor_user_id: str,
    replace_keys: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    submitted = dict(patch) if isinstance(patch, dict) else {}
    refuse_connection_keys(submitted)
    return await write_project_config(
        db,
        project=project,
        patch=submitted,
        actor_user_id=actor_user_id,
        normalize=_normalize_section,
        # The model policy's own check reads the stored grant, so it gets the submitted value unmerged.
        replace_keys=replace_keys | {MODEL_POLICY_CONFIG_KEY},
    )


def refuse_connection_keys(patch: dict[str, Any]) -> None:
    refused = refused_connection_keys(patch)
    if refused:
        raise connection_keys_refusal(refused)


def checked_model_policy(value: Any, *, stored: Any = None) -> StoredModelPolicy:
    try:
        return submitted_model_policy(value, stored=stored)
    except ModelPolicyShapeError as error:
        raise config_field_refusal(error.code, error.field) from None


def _normalize_section(key: str, value: Any, stored: Any) -> Any:
    if key == MODEL_POLICY_CONFIG_KEY:
        return checked_model_policy(value, stored=stored)
    return _normalize_project_config_value(key, value)


__all__ = [
    "CODE_CONNECTION_KEY_REFUSED",
    "apply_project_config_patch",
    "checked_model_policy",
    "get_project_config_payload",
    "merge_project_config",
    "refuse_connection_keys",
]
