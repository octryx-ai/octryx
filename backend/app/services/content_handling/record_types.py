"""The plan's part of a decision record's ``obligation`` JSON, shared by every content-security record."""

from typing import Literal, TypedDict

Action = Literal["refuse", "mask", "reroute", "mask_reroute", "report", "none", "review"]
HandlingSurface = Literal["platform", "gateway", "commands"]


class HandlingRecord(TypedDict):
    kind: Literal["content_handling"]
    surface: HandlingSurface
    applied: dict[str, Action]
    informational: list[str]
    workspace_setting: list[str]  # the kinds a Workspace setting decided, not a shipped default


__all__ = ["Action", "HandlingRecord", "HandlingSurface"]
