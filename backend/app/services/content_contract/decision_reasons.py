"""The reasons a content decision refuses a request with."""

from __future__ import annotations

REASON_CONTENT_POLICY_DENIED = "content_policy_denied"
REASON_CONTENT_POLICY_UNAVAILABLE = "content_policy_unavailable"
REASON_SCAN_UNFINISHED = "content_scan_unfinished"

__all__ = ["REASON_CONTENT_POLICY_DENIED", "REASON_CONTENT_POLICY_UNAVAILABLE", "REASON_SCAN_UNFINISHED"]
