"""One Cedar query per enforcement point, built from the inputs the existing decision received."""

from __future__ import annotations

from ..agent_gateway.gateway_point import POINT_GATEWAY_TOOL_CHECK
from ..agent_gateway.seat_admission import POINT_SEAT, seat_query
from ..devices.device_point import POINT_DEVICE_DISPATCH
from ..policy_evaluation.content_points import POINT_TOOL_RESULT
from ..policy_evaluation.model_admission import EMPTY_CONTENT, POINT_MODEL_ADMISSION, alias_approved_for, model_query
from ..policy_evaluation.point_query import PointQuery
from ..policy_evaluation.remote_admission import POINT_REMOTE_MODEL, remote_query
from ..policy_evaluation.tool_admission import POINT_TOOL_ADMISSION, tool_query

POINTS: tuple[str, ...] = (
    POINT_SEAT, POINT_MODEL_ADMISSION, POINT_REMOTE_MODEL, POINT_TOOL_ADMISSION, POINT_GATEWAY_TOOL_CHECK,
    POINT_TOOL_RESULT, POINT_DEVICE_DISPATCH,
)


__all__ = [
    "EMPTY_CONTENT",
    "POINTS",
    "POINT_DEVICE_DISPATCH",
    "POINT_GATEWAY_TOOL_CHECK",
    "POINT_MODEL_ADMISSION",
    "POINT_REMOTE_MODEL",
    "POINT_SEAT",
    "POINT_TOOL_ADMISSION",
    "POINT_TOOL_RESULT",
    "PointQuery",
    "alias_approved_for",
    "model_query",
    "remote_query",
    "seat_query",
    "tool_query",
]
