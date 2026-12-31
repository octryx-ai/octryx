"""The evidence envelope a tool writes into its result: the family it answers, its status, target and window."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .provider_metadata import policy_map

OK, EMPTY, UNAVAILABLE, REFUSED = "ok", "empty", "unavailable", "refused"
STATUSES = (OK, EMPTY, UNAVAILABLE, REFUSED)
ENVELOPE_VERSION = 1

TOOL_FAMILY: dict[str, str] = {
    "knowledge_search": "knowledge",
    "knowledge_read": "knowledge",
    **policy_map("FAMILIES"),
}
# The server tools that write their own envelope. Only theirs is trusted: any other tool's result could carry
# an ``evidence`` key from remote content.
ENVELOPE_TOOLS = frozenset({"get_pod_logs", "list_failed_pods", "get_k8s_events", "query_loki", "query_prometheus",
                            "list_jenkins_builds"})


def evidence_envelope(family: str, status: str, *, target_id: str | None, namespace: str | None,
                      window: dict | None, count: int, reason: str = "") -> dict:
    window = window if isinstance(window, Mapping) else None
    return {
        "v": ENVELOPE_VERSION,
        "family": family,
        "status": status,
        "target_id": target_id or None,
        "namespace": namespace or None,
        "window": {"start": window.get("start"), "end": window.get("end")} if window else None,
        "count": max(0, int(count or 0)),
        "reason": str(reason or "")[:200],
    }


def with_envelope(result: dict[str, Any], envelope: dict[str, Any]) -> dict[str, Any]:
    return {"evidence": envelope, **{key: value for key, value in result.items() if key != "evidence"}}


__all__ = [
    "EMPTY",
    "ENVELOPE_TOOLS",
    "ENVELOPE_VERSION",
    "OK",
    "REFUSED",
    "STATUSES",
    "TOOL_FAMILY",
    "UNAVAILABLE",
    "evidence_envelope",
    "with_envelope",
]
