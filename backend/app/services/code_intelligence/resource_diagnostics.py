"""Counts of resource references the graph could not resolve, and the bounded sample of their warnings."""
# The counts come from the extractor as numbers. Warning texts are for people and are never parsed.
# Payloads and runs written before the counts existed read as zero unresolved resource references.
# Whether their scan was complete is unknown, so they read as incomplete, and a full sample as truncated.

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.models import CodeGraphRun

MAX_RESOURCE_WARNINGS = 100
_COUNT_KEYS = ("unresolved_sql_count", "unresolved_runtime_count", "warning_count")


def summarize_resource_diagnostics(
    reported: Any, warnings: Any, *, local_warnings: Sequence[str] = ()
) -> tuple[dict[str, Any], list[str]]:
    # Return normalized diagnostics and the warning sample.
    # ``reported`` describes ``warnings`` before any cap. Each of ``local_warnings`` names a resource the
    # caller could not scan and is not part of the reported count. Entries that are not text are counted
    # but never returned. Other malformed input raises ``ValueError``.
    if not isinstance(warnings, list):
        raise ValueError("resource warnings must be a list")
    diagnostics = _read_reported(reported, possibly_clipped=len(warnings) >= MAX_RESOURCE_WARNINGS)
    messages = [warning for warning in warnings if isinstance(warning, str)]
    sample = [*local_warnings, *messages][:MAX_RESOURCE_WARNINGS]
    warning_count = max(diagnostics["warning_count"], len(warnings)) + len(local_warnings)
    return {
        **diagnostics,
        "warning_count": warning_count,
        "warnings_truncated": diagnostics["warnings_truncated"] or warning_count > len(sample),
        "scan_incomplete": diagnostics["scan_incomplete"] or bool(local_warnings),
    }, sample


def unresolved_resource_count(diagnostics: dict[str, Any]) -> int:
    return diagnostics["unresolved_sql_count"] + diagnostics["unresolved_runtime_count"]


def record_resource_diagnostics(graph_run: CodeGraphRun, payload: dict[str, Any]) -> None:
    # Add the resource counts to a run whose unresolved count covers only its stored rows. Call once per run.
    diagnostics, sample = _summarize_stored(payload)
    graph_run.unresolved_reference_count += unresolved_resource_count(diagnostics)
    graph_run.run_metadata = {
        **graph_run.run_metadata,
        "resource_diagnostics": diagnostics,
        "resource_warnings": sample,
    }


def run_resource_diagnostics(graph_run: CodeGraphRun) -> dict[str, Any]:
    return _summarize_stored(graph_run.run_metadata or {})[0]


def run_resource_warnings(graph_run: CodeGraphRun) -> list[str]:
    return _summarize_stored(graph_run.run_metadata or {})[1]


def has_valid_resource_diagnostics(payload: dict[str, Any]) -> bool:
    try:
        _summarize_stored(payload)
    except ValueError:
        return False
    return True


def _summarize_stored(stored: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    return summarize_resource_diagnostics(stored.get("resource_diagnostics"), stored.get("resource_warnings", []))


def _read_reported(reported: Any, *, possibly_clipped: bool) -> dict[str, Any]:
    if reported is None:
        reported = {}
    if not isinstance(reported, dict):
        raise ValueError("resource diagnostics must be an object")
    counts = {key: reported.get(key, 0) for key in _COUNT_KEYS}
    flags = {
        "warnings_truncated": reported.get("warnings_truncated", possibly_clipped),
        "scan_incomplete": reported.get("scan_incomplete", True),
    }
    valid_counts = all(type(count) is int and count >= 0 for count in counts.values())
    if not valid_counts or not all(isinstance(flag, bool) for flag in flags.values()):
        raise ValueError("resource diagnostics have invalid values")
    return {**counts, **flags}


__all__ = [
    "MAX_RESOURCE_WARNINGS",
    "has_valid_resource_diagnostics",
    "record_resource_diagnostics",
    "run_resource_diagnostics",
    "run_resource_warnings",
    "summarize_resource_diagnostics",
    "unresolved_resource_count",
]
