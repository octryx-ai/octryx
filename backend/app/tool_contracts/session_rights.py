"""What a session may call on the session MCP endpoint, and the class of the tools only that endpoint has."""

from __future__ import annotations

from dataclasses import dataclass

from .capability_requirements import (
    CAPABILITY_CHANGE,
    CAPABILITY_DELIVER,
    CAPABILITY_READ_ONLY,
    capability_covers,
    tool_required_capability,
)
from .surfaces import MCP_CHANGE_TOOLS, PHASE_RUN_TOOLS
from .visibility import tool_name_matches_any_pattern

#: Endpoint tools that do what a registry tool does: that tool's class, Workspace policy and approval decide the call.
REGISTRY_TWINS = {"episode_summary": "knowledge_episode_summary"}
ENDPOINT_TOOL_CLASSES = {
    "session_ingest": CAPABILITY_CHANGE,  # its transcript becomes Workspace Knowledge
    "approval_request": CAPABILITY_READ_ONLY,  # only asks a person
    "code_graph_search": CAPABILITY_READ_ONLY,
    "code_graph_impact": CAPABILITY_READ_ONLY,
    "rest_operations": CAPABILITY_READ_ONLY,
    "rest_call": CAPABILITY_READ_ONLY,  # each operation behind it is judged by its own class
    # A stored analysis is a Work item note, which a reading session may write too.
    "work_item_analyze": CAPABILITY_READ_ONLY,
    "work_item_analysis_submit": CAPABILITY_READ_ONLY,
}


def session_tool_class(tool_name: str) -> str:
    return ENDPOINT_TOOL_CLASSES.get(tool_name) or tool_required_capability(REGISTRY_TWINS.get(tool_name, tool_name))


@dataclass(frozen=True, slots=True)
class SessionToolRights:
    capability_class: str = CAPABILITY_READ_ONLY
    phase_tools: frozenset[str] | None = None
    named_changes: frozenset[str] | None = None
    denied: frozenset[str] = frozenset()
    # Kept as patterns: they also reach names no contract lists, such as a Workspace's own REST operations.
    denied_patterns: tuple[str, ...] = ()
    # A client without a launcher session: only external writes, each approved by a person, as in a read-only chat.
    approved_writes_only: bool = False

    def denies(self, tool_name: str) -> bool:
        names = {tool_name, REGISTRY_TWINS.get(tool_name, tool_name)}
        return bool(names & self.denied) or any(
            tool_name_matches_any_pattern(name, list(self.denied_patterns)) for name in names)

    def in_phase(self, tool_name: str) -> bool:
        if self.denies(tool_name):
            return False
        return self.phase_tools is None or tool_name in self.phase_tools or tool_name in PHASE_RUN_TOOLS

    def call_class(self, tool_name: str, *, approved_per_call: bool = False) -> str:
        if self.approved_writes_only and approved_per_call:
            return CAPABILITY_DELIVER
        if self.named_changes is not None and tool_name not in self.named_changes:
            return CAPABILITY_READ_ONLY
        return self.capability_class

    def allows(self, tool_name: str, *, approved_per_call: bool = False) -> bool:
        run_class = self.call_class(tool_name, approved_per_call=approved_per_call)
        return self.in_phase(tool_name) and capability_covers(run_class, session_tool_class(tool_name))

    @property
    def change_tools(self) -> frozenset[str]:
        return frozenset(name for name in MCP_CHANGE_TOOLS if self.allows(name))


__all__ = ["ENDPOINT_TOOL_CLASSES", "REGISTRY_TWINS", "SessionToolRights", "session_tool_class"]
