"""The ``obligation`` JSON of a platform model call's decision record."""

from typing import Any, Literal, NotRequired, TypedDict

from ..content_handling.record_types import Action, HandlingRecord

CallSurface = Literal["messages", "message_extras", "replay_arguments", "offered_tools", "request"]
CallPoint = Literal["model_call", "model_call_direct"]
CallStage = Literal["input", "reroute", "cedar", "final_bytes"]


class AppliedEntry(TypedDict):
    surface: CallSurface
    kind: str
    requested: Action
    applied: Action
    reason: NotRequired[str]


class CallTarget(TypedDict):
    requested: str
    handling: str  # the governance alias a rerouting kind sent the call to
    final: str
    admitted: NotRequired[Literal[False]]


class ModelCallObligation(HandlingRecord):
    point: CallPoint
    requested: dict[str, Action]
    surfaces: list[AppliedEntry]
    outcome: Literal["forwarded", "refused"]
    reason: NotRequired[str]
    stage: NotRequired[CallStage]
    withheld: NotRequired[dict[CallSurface, int]]
    target: NotRequired[CallTarget]
    reported_before: NotRequired[dict[str, str]]  # kind -> the earlier record that reported it
    reply_refused: NotRequired[Literal[True]]
    cedar: NotRequired[dict[str, Any]]


__all__ = [
    "AppliedEntry",
    "CallPoint",
    "CallStage",
    "CallSurface",
    "CallTarget",
    "ModelCallObligation",
]
