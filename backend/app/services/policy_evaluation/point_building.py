"""The parts every enforcement point builds its Cedar question from: Workspace, principal and rendered policies."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .cedar_text import GeneratedPolicy, render
from .engine import CedarRequest, EntityRef
from .entities import principal_entities, workspace_entity
from .point_query import PointQuery
from .request_principal import Principal, current_principal


def bound_principal() -> Principal:
    # A point given no principal uses the request's bound one; outside any request it is ``User::"unknown"``.
    return current_principal() or principal_entities(None)


def classified_workspace(
    workspace_id: str | None, classification: Any
) -> tuple[str | None, tuple[EntityRef, Mapping[str, Any]]]:
    resolved = classification is not None and classification.resolved
    level = classification.classification if resolved else None
    return level, workspace_entity(workspace_id, classification=level,
                                   classification_rank=classification.rank if resolved else None)


def point_question(point: str, action: str, workspace: EntityRef, principal: EntityRef, resource: str,
                   policies: list[GeneratedPolicy], requests: list[CedarRequest], entities: list[Mapping[str, Any]],
                   *, log_resource: str = "") -> PointQuery:
    return PointQuery(point, action, workspace.id, principal, resource, render(policies), tuple(requests),
                      tuple(entities), log_resource)


__all__ = ["bound_principal", "classified_workspace", "point_question"]
