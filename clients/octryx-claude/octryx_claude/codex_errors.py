"""Fixed labels for the errors that Codex reports."""

from __future__ import annotations

from typing import Any

ERROR_OTHER = "codex_error_other"
_ERROR_KINDS = ("contextWindowExceeded", "sessionBudgetExceeded", "usageLimitExceeded", "rateLimitExceeded",
                "flexUnavailable", "serverOverloaded", "modelNotFound", "policyCapacityUnavailable", "cyberPolicy",
                "misalignmentPolicyViolation", "tooManyDenials", "internalServerError", "unauthorized", "badRequest",
                "threadRollbackFailed", "sandboxError", "inferenceHookDenied", "httpConnectionFailed",
                "responseStreamConnectionFailed", "responseStreamDisconnected", "responseTooManyFailedAttempts")
# Codex's own fixed wording, matched only at the start of a message whose structured kind does not say what failed.
_STREAM_PREFIX = "stream disconnected before completion: "
_MESSAGE_KINDS = (
    ("incomplete response, reason: max_output_tokens", "maxOutputTokens"),
    ("incomplete response returned, reason: max_output_tokens", "maxOutputTokens"),
    ("codex ran out of room in the model's context window", "contextWindowExceeded"),
    ("stream closed before response.completed", "responseStreamDisconnected"),
    ("websocket closed by server before response.completed", "responseStreamDisconnected"),
    ("idle timeout waiting for sse", "responseStreamDisconnected"),
    ("idle timeout waiting for websocket", "responseStreamDisconnected"),
)


def error_kind(error: Any) -> str:
    # The error's free text is only compared, never returned.
    error = error if isinstance(error, dict) else {}
    info = error.get("codexErrorInfo")
    names = [info] if isinstance(info, str) else info if isinstance(info, dict) else ()
    kind = next((name for name in names if name in _ERROR_KINDS), "")
    if kind in ("", "responseStreamDisconnected"):  # Codex reports a response cut at its output limit as either
        details = error.get("incomplete_details")
        if isinstance(details, dict) and details.get("reason") == "max_output_tokens":
            return "codex_error_maxOutputTokens"
        kind = _message_kind(error.get("message")) or _message_kind(error.get("additionalDetails")) or kind
    return f"codex_error_{kind}" if kind else ERROR_OTHER


def _message_kind(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    text = " ".join(text[:500].split()).replace("\u2019", "'").lower().removeprefix(_STREAM_PREFIX)
    return next((kind for start, kind in _MESSAGE_KINDS
                 if text.startswith(start) and text[len(start):len(start) + 1] in " .,:;("), "")


__all__ = ["ERROR_OTHER", "error_kind"]
