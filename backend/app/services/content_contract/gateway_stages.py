"""Where a gateway request stopped and how it ended, as its content decision record names it."""

from __future__ import annotations

STAGE_BODY = "body"
STAGE_CONTENT = "content"
STAGE_TOOL_RESULT_POLICY = "tool_result_policy"
STAGE_CEDAR = "cedar"
STAGE_BUDGET = "budget"
STAGE_UPSTREAM = "upstream"
OUTCOME_FORWARDED = "forwarded"
OUTCOME_REFUSED = "refused"
OUTCOME_NOT_SENT = "not_sent"
REASON_NOT_DISPATCHED = "not_dispatched"

__all__ = [
    "OUTCOME_FORWARDED",
    "OUTCOME_NOT_SENT",
    "OUTCOME_REFUSED",
    "REASON_NOT_DISPATCHED",
    "STAGE_BODY",
    "STAGE_BUDGET",
    "STAGE_CEDAR",
    "STAGE_CONTENT",
    "STAGE_TOOL_RESULT_POLICY",
    "STAGE_UPSTREAM",
]
