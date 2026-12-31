"""Owner normalization of each project config key before it is stored."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from fastapi import HTTPException

from app.services.agent_gateway.policy_keys import AGENT_GATEWAY_POLICY_CONFIG_KEY
from app.services.agent_gateway.workspace_section import normalize_gateway_section

from ...data_classification.workspace_section import normalize_data_policy_section
from ...data_policy_contract import DATA_POLICY_CONFIG_KEY
from ...repository_bootstrap import normalize_repository_bootstrap_config
from ...runtime_policy_bundle.workspace_section import RUNTIME_POLICY_CONFIG_KEY, normalize_runtime_policy_section
from ...standing_approvals.tool_rules import STANDING_TOOL_APPROVALS_CONFIG_KEY, normalize_standing_section
from ...tool_approval_policy import APPROVAL_POLICY_CONFIG_KEY, normalize_approval_section
from ...work_item_analysis.settings import CONFIG_KEY as WORK_ITEM_ANALYSIS_CONFIG_KEY
from ...work_item_analysis.settings import normalize_analysis_section
from ...workflow_routing.proposal_policy import (
    WORKFLOW_PROPOSAL_POLICY_CONFIG_KEY,
    WorkflowProposalPolicyError,
    normalize_workflow_proposal_policy,
)
from ...workspace_config.sections import LOWER_SECTION_NORMALIZERS


def _workflow_proposal_section(value: Any) -> Any:
    try:
        return normalize_workflow_proposal_policy(value)
    except WorkflowProposalPolicyError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


def _mcp_section(value: Any) -> Any:
    from ...mcp_access_policy import McpPolicyError, normalized_mcp_policy

    try:
        return normalized_mcp_policy(value)
    except McpPolicyError as error:
        raise HTTPException(
            status_code=400, detail={"errors": [{"code": error.code, "path": error.path}]}
        ) from None


def _corp_identity_section(value: Any) -> Any:
    from ...corp_identity.workspace import CorporateIdentityError, normalize_workspace_profile_id

    try:
        return normalize_workspace_profile_id(value)
    except CorporateIdentityError as error:
        raise HTTPException(status_code=400, detail={"errors": [{"code": error.code}]}) from None


def _task_model_section(value: Any) -> dict[str, str]:
    from ...config_contracts.task_models import TASK_KEYS

    if not isinstance(value, dict) or set(value) - TASK_KEYS or not all(
        isinstance(item, str) and item for item in value.values()
    ):
        raise HTTPException(status_code=400, detail={"errors": [{"code": "model_task_overrides_invalid"}]})
    return dict(value)


def _repository_bootstrap_section(value: Any) -> Any:
    return normalize_repository_bootstrap_config(value if isinstance(value, dict) else {})


# The owners that write their own section bring the same normalizer to the Workspace config store.
_SECTION_NORMALIZERS: Mapping[str, Callable[[Any], Any]] = MappingProxyType({
    **LOWER_SECTION_NORMALIZERS,
    DATA_POLICY_CONFIG_KEY: normalize_data_policy_section,
    AGENT_GATEWAY_POLICY_CONFIG_KEY: normalize_gateway_section,
    STANDING_TOOL_APPROVALS_CONFIG_KEY: normalize_standing_section,
    WORK_ITEM_ANALYSIS_CONFIG_KEY: normalize_analysis_section,
    APPROVAL_POLICY_CONFIG_KEY: normalize_approval_section,
    RUNTIME_POLICY_CONFIG_KEY: normalize_runtime_policy_section,
    WORKFLOW_PROPOSAL_POLICY_CONFIG_KEY: _workflow_proposal_section,
    "mcp_policy": _mcp_section,
    "corp_identity_profile_id": _corp_identity_section,
    "model_task_overrides": _task_model_section,
    "repository_bootstrap": _repository_bootstrap_section,
})


def _normalize_project_config_value(key: str, value: Any) -> Any:
    normalize = _SECTION_NORMALIZERS.get(key)
    return normalize(value) if normalize is not None else value
