"""The ``obligation`` and ``content`` JSON of a gateway request's and a tool result's decision record."""

from typing import Any, Literal, NotRequired, TypedDict

from ..content_detection.stored_types import ScanSummary
from ..content_handling.record_types import Action

GatewayOutcomeName = Literal["forwarded", "refused", "not_sent"]
GatewayStage = Literal["body", "content", "tool_result_policy", "cedar", "budget", "upstream", "dispatch"]
Released = Literal["unchanged", "masked", "blocked", "kept_by_client"]


class GatewayObligation(TypedDict):
    kind: Literal["content_handling"]
    surface: Literal["gateway"]
    applied: dict[str, Action]
    informational: list[str]
    workspace_setting: NotRequired[list[str]]  # absent when the request was refused before its plan was read
    requested: dict[str, Action]
    outcome: GatewayOutcomeName
    target: str
    reason: NotRequired[str]
    stage: NotRequired[GatewayStage]
    fixed: NotRequired[Literal["unfinished", "unreadable", "prompt_injection"]]
    cedar: NotRequired[dict[str, Any]]
    upstream_status: NotRequired[str]


class ToolResultObligation(TypedDict):
    point: Literal["tool_result"]
    released: Released
    reason: NotRequired[str]
    cedar: NotRequired[dict[str, Any]]
    withheld: NotRequired[int]
    # The plan's part, absent when the plan acted on no kind found or the examination did not finish.
    kind: NotRequired[Literal["content_handling"]]
    surface: NotRequired[Literal["platform"]]
    applied: NotRequired[dict[str, Action]]
    informational: NotRequired[list[str]]
    workspace_setting: NotRequired[list[str]]
    requested: NotRequired[dict[str, Action]]
    applies_at: NotRequired[dict[str, Literal["model_entrance"]]]


class EmptyContent(TypedDict):
    pass


class UnfinishedContent(TypedDict):
    scanned: Literal[True]
    complete: Literal[False]
    unfinished: Literal[True]


class InjectionCount(TypedDict):
    count: int


class GatewayContent(ScanSummary):
    prompt_injection: NotRequired[InjectionCount]
    masked: NotRequired[int]  # values masked in the sent body
    withheld: NotRequired[int]  # texts withheld because their examination did not finish


# An unfinished examination records only its fixed disposition: no finding-derived count.
GatewayRecordContent = GatewayContent | UnfinishedContent | EmptyContent


class ToolResultContent(TypedDict):
    found: dict[str, int]  # detector -> count


__all__ = [
    "EmptyContent",
    "GatewayContent",
    "GatewayObligation",
    "GatewayOutcomeName",
    "GatewayRecordContent",
    "GatewayStage",
    "InjectionCount",
    "Released",
    "ToolResultContent",
    "ToolResultObligation",
    "UnfinishedContent",
]
