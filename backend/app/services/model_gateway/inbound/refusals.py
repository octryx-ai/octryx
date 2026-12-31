"""The inbound gateway's refusals as HTTP answers, in the Anthropic and the OpenAI error shape."""

from __future__ import annotations

from fastapi.responses import JSONResponse

from ...gateway_contract.agent import HEADER_GATEWAY_REASON, HEADER_GATEWAY_STATE
from ...gateway_contract.errors import (
    GATEWAY_STATE_ALIAS_DENIED,
    GATEWAY_STATE_CAPABILITY_NOT_PROVEN,
    GATEWAY_STATE_CONTENT_POLICY_DENIED,
    GATEWAY_STATE_CONTEXT_PRESSURE,
    GATEWAY_STATE_DATA_POLICY_DENIED,
    LiteLLMGatewayError,
)
from ...gateway_contract.refusals import (
    ANTHROPIC_ERROR_TYPES,
    ERROR_TYPE_API,
    ERROR_TYPE_AUTHENTICATION,
    ERROR_TYPE_INVALID_REQUEST,
    ERROR_TYPE_NOT_FOUND,
    ERROR_TYPE_OVERLOADED,
    ERROR_TYPE_PERMISSION,
    ERROR_TYPE_RATE_LIMIT,
    MODEL_NOT_ADMITTED_HINT,
    REASON_ADDITIONAL_TOOLS,
    REASON_ALIAS_NOT_LISTED,
    REASON_ALIAS_PROVIDER_AMBIGUOUS,
    REASON_BODY_INVALID,
    REASON_BODY_TOO_LARGE,
    REASON_BUDGET_EXCEEDED,
    REASON_BUDGET_REQUEST_SIZE_UNKNOWN,
    REASON_COUNT_TOKENS_UNSUPPORTED,
    REASON_SECRET_DETECTED,
    STATE_DENIED,
    STATE_NEEDS_CONFIGURATION,
    InboundRefusal,
    error_type_for_status,
    refusal,
)

# Admission-time gateway states that are policy decisions rather than gaps.
_POLICY_GATEWAY_STATES = frozenset(
    {GATEWAY_STATE_ALIAS_DENIED, GATEWAY_STATE_DATA_POLICY_DENIED, GATEWAY_STATE_CONTENT_POLICY_DENIED,
     GATEWAY_STATE_CAPABILITY_NOT_PROVEN}
)


def refusal_for_admission_error(exc: LiteLLMGatewayError) -> InboundRefusal:
    reason = exc.denial_reason or exc.gateway_state
    if exc.gateway_state == GATEWAY_STATE_ALIAS_DENIED:
        return refusal(STATE_DENIED, reason, hint=MODEL_NOT_ADMITTED_HINT)
    if exc.gateway_state in _POLICY_GATEWAY_STATES:
        return refusal(STATE_DENIED, reason)
    return refusal(STATE_NEEDS_CONFIGURATION, reason)


def anthropic_error_response(item: InboundRefusal) -> JSONResponse:
    return JSONResponse(
        status_code=item.http_status,
        content={"type": "error", "error": {"type": item.error_type, "message": item.message()}},
        headers={
            **dict(item.headers),
            HEADER_GATEWAY_STATE: item.state,
            HEADER_GATEWAY_REASON: item.reason,
        },
    )


# OpenAI error shape (the ``/openai`` Responses route for Codex). ``code`` is the gateway reason, except for a
# context-window overflow: Codex compacts on ``context_length_exceeded`` and only on that code.
OPENAI_ERROR_TYPE_SERVER = "server_error"
OPENAI_CONTEXT_LENGTH_CODE = "context_length_exceeded"
_OPENAI_TYPE_FOR_STATUS = {
    400: ERROR_TYPE_INVALID_REQUEST,
    401: ERROR_TYPE_AUTHENTICATION,
    403: ERROR_TYPE_PERMISSION,
    404: ERROR_TYPE_NOT_FOUND,
    413: ERROR_TYPE_INVALID_REQUEST,
    429: "rate_limit_error",
}


def openai_error_type_for_status(status: int) -> str:
    if status in _OPENAI_TYPE_FOR_STATUS:
        return _OPENAI_TYPE_FOR_STATUS[status]
    return OPENAI_ERROR_TYPE_SERVER if status >= 500 else ERROR_TYPE_INVALID_REQUEST


def openai_error_code(item: InboundRefusal) -> str:
    return OPENAI_CONTEXT_LENGTH_CODE if item.state == GATEWAY_STATE_CONTEXT_PRESSURE else item.reason


def openai_error_response(item: InboundRefusal) -> JSONResponse:
    return JSONResponse(
        status_code=item.http_status,
        content={"error": {"message": item.message(), "type": openai_error_type_for_status(item.http_status),
                           "param": None, "code": openai_error_code(item)}},
        headers={
            **dict(item.headers),
            HEADER_GATEWAY_STATE: item.state,
            HEADER_GATEWAY_REASON: item.reason,
        },
    )


__all__ = [
    "ANTHROPIC_ERROR_TYPES",
    "ERROR_TYPE_API",
    "ERROR_TYPE_AUTHENTICATION",
    "ERROR_TYPE_INVALID_REQUEST",
    "ERROR_TYPE_NOT_FOUND",
    "ERROR_TYPE_OVERLOADED",
    "ERROR_TYPE_PERMISSION",
    "ERROR_TYPE_RATE_LIMIT",
    "MODEL_NOT_ADMITTED_HINT",
    "OPENAI_CONTEXT_LENGTH_CODE",
    "REASON_ADDITIONAL_TOOLS",
    "REASON_ALIAS_NOT_LISTED",
    "REASON_ALIAS_PROVIDER_AMBIGUOUS",
    "REASON_BODY_INVALID",
    "REASON_BODY_TOO_LARGE",
    "REASON_BUDGET_EXCEEDED",
    "REASON_BUDGET_REQUEST_SIZE_UNKNOWN",
    "REASON_COUNT_TOKENS_UNSUPPORTED",
    "REASON_SECRET_DETECTED",
    "InboundRefusal",
    "anthropic_error_response",
    "error_type_for_status",
    "openai_error_code",
    "openai_error_response",
    "refusal",
    "refusal_for_admission_error",
]
