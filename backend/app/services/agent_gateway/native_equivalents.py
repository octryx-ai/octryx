"""The native engine tools a denied platform tool stands for, so a deny holds for both."""

from __future__ import annotations

from collections.abc import Iterable

from .tool_check import SHELL_TOOL_NAMES

#: Platform tool -> the Claude Code native tools that do the same thing. Explicit, closed, reviewed.
NATIVE_EQUIVALENTS: dict[str, frozenset[str]] = {
    "read_workspace_file": frozenset({"Read", "NotebookRead"}),
    "grep_workspace": frozenset({"Grep"}),
    "glob_workspace_files": frozenset({"Glob"}),
    "list_workspace_directory": frozenset({"LS"}),
    "web_fetch": frozenset({"WebFetch"}),
    "web_search": frozenset({"WebSearch"}),
    "bash": SHELL_TOOL_NAMES,  # every tool that runs a shell command
    "write_workspace_file": frozenset({"Write"}),
    "edit_workspace_file": frozenset({"Edit"}),
    "multi_edit_workspace_file": frozenset({"MultiEdit"}),
}


def native_tool_denied(tool_name: str, denied: Iterable[str]) -> str | None:
    return next((tool for tool in sorted(set(denied)) if tool_name in NATIVE_EQUIVALENTS.get(tool, ())), None)


__all__ = ["NATIVE_EQUIVALENTS", "native_tool_denied"]
