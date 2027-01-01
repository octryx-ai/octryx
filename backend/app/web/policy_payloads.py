"""The JSON of a budget policy and an exec policy as the admin panels show them."""

from __future__ import annotations

from typing import Any

from ..models import BudgetPolicy, ExecPolicyConfig
from ..services.exec_policy import normalize_exec_policy_config
from ..time_utils import utc_isoformat

__all__ = ["serialize_budget_policy", "serialize_exec_policy_config"]


def serialize_budget_policy(policy: BudgetPolicy) -> dict[str, Any]:
    return {
        "id": policy.id,
        "name": policy.name or "",
        "userId": policy.user_id or "",
        "projectId": policy.project_id or "",
        "dailyRequestLimit": int(policy.daily_request_limit) if policy.daily_request_limit is not None else None,
        "dailyTokenLimit": int(policy.daily_token_limit) if policy.daily_token_limit is not None else None,
        "dailyCostLimit": float(policy.daily_cost_limit) if policy.daily_cost_limit is not None else None,
        "warnAtPercent": int(policy.warn_at_percent or 80),
        "blockAtPercent": int(policy.block_at_percent or 100),
        "isActive": bool(policy.is_active),
        "createdAt": utc_isoformat(policy.created_at),
        "updatedAt": utc_isoformat(policy.updated_at),
    }


def serialize_exec_policy_config(config: ExecPolicyConfig) -> dict[str, Any]:
    project = getattr(config, "project", None)
    return {
        "id": config.id,
        "name": config.name or "",
        "projectId": config.project_id or "",
        "projectName": project.name if project else "",
        "priority": int(config.priority or 0),
        "isActive": bool(config.is_active),
        "config": normalize_exec_policy_config(config.config_json or {}),
        "createdAt": utc_isoformat(config.created_at),
        "updatedAt": utc_isoformat(config.updated_at),
    }
