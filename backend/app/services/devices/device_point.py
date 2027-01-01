"""The ``device_dispatch`` enforcement point's Cedar query: may this user run a chat request of the Workspace on this
device with this profile?"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.data_classification.policy_rules import LevelRules

from ..policy_evaluation.classified import ResolvedClassification
from ..policy_evaluation.engine import CedarRequest, entity_value
from ..policy_evaluation.entities import device_entity
from ..policy_evaluation.point_building import bound_principal as _bound_principal
from ..policy_evaluation.point_building import classified_workspace as _classified_workspace
from ..policy_evaluation.point_building import point_question as _query
from ..policy_evaluation.point_query import PointQuery
from ..policy_evaluation.request_principal import Principal
from ..policy_evaluation.schema import ACTION_RUN_ON_DEVICE
from .device_translator import device_level_policies, device_platform_policies, workspace_device_policies

POINT_DEVICE_DISPATCH = "device_dispatch"


def device_query(
    *, workspace_id: str, classification: ResolvedClassification | None, rules: LevelRules | None,
    raw_policy: Mapping[str, Any] | None, device: Any, profile: str, folder_allowlisted: bool,
    principal: Principal | None = None,
) -> PointQuery:
    level, (workspace, workspace_record) = _classified_workspace(workspace_id, classification)
    resource, resource_record = device_entity(device.id, owner_user_id=device.owner_user_id, os=device.os,
                                              profiles=device.profiles or [], status=device.status)
    principal, principal_records = principal or _bound_principal()
    policies = device_platform_policies()
    if level and rules is not None:
        policies += device_level_policies(level, device_runs_allowed=rules.device_runs_allowed)
    policies += workspace_device_policies(workspace.id, raw_policy)
    request = CedarRequest(principal, ACTION_RUN_ON_DEVICE, resource, {
        "workspace": entity_value(workspace), "profile": profile, "folder_allowlisted": bool(folder_allowlisted)})
    return _query(POINT_DEVICE_DISPATCH, ACTION_RUN_ON_DEVICE, workspace, principal, resource.label(), policies,
                  [request], [*principal_records, workspace_record, resource_record])


__all__ = ["device_query"]
