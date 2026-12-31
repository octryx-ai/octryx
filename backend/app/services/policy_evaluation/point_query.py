"""The question an enforcement point asks Cedar; the points that build it live with their facts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .engine import CedarRequest, EntityRef


@dataclass(frozen=True, slots=True)
class PointQuery:
    point: str
    action: str
    workspace_id: str
    principal: EntityRef
    resource: str
    policies: str
    requests: tuple[CedarRequest, ...]
    entities: tuple[Mapping[str, Any], ...]
    # What the decision log stores instead of ``resource`` (empty: ``resource`` is safe to store).
    log_resource: str = ""
    # Store names and counts only. Draft comparisons use the draft detectors.
    log_content: Mapping[str, Any] | None = None
    draft_requests: tuple[CedarRequest, ...] | None = None
    record_denials: bool = False
    # A gateway or model-call wrapper may already own the audit event.
    recorded: bool = True


__all__ = ["PointQuery"]
