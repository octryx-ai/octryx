"""Read the tool calls a governed client reported: their parameters, their order and the command they ran."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from ...models import ToolCall
from ..command_analysis.command_match import segment_matches
from ..command_analysis.command_parser import command_segments
from .tool_check import shell_command


def call_parameters(row: ToolCall) -> dict[str, Any]:
    return row.parameters if isinstance(row.parameters, dict) else {}


def _reported_at(row: ToolCall) -> tuple[datetime, int]:
    block_index = call_parameters(row).get("block_index")
    return (row.created_at or datetime.min, block_index if type(block_index) is int else 0)


def in_report_order(rows: Iterable[ToolCall]) -> list[ToolCall]:
    return sorted(rows, key=_reported_at)


def runs_command(row: ToolCall, prefixes: Sequence[Sequence[str]]) -> bool:
    command = shell_command(row.tool_name, call_parameters(row))
    segments = command_segments(command) if command is not None else None
    return bool(segments) and any(segment_matches(segment, prefix) for segment in segments for prefix in prefixes)


__all__ = ["call_parameters", "in_report_order", "runs_command"]
