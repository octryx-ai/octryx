"""Classify any exception of a model call into the closed runtime error taxonomy."""

from __future__ import annotations

import json
import socket

import httpx

from app.agent.contracts.runtime_errors import (
    CLASSIFICATION_SOURCE_DEFAULT,
    CLASSIFICATION_SOURCE_EXCEPTION_TYPE,
    CLASSIFICATION_SOURCE_EXPLICIT,
    CLASSIFICATION_SOURCE_MESSAGE_PATTERN,
    PROVIDER_ERROR_CLASS_SOURCES,
    RUNTIME_ERROR_CLASSES,
    RUNTIME_ERROR_CONTEXT_PRESSURE,
    RUNTIME_ERROR_MALFORMED_RESPONSE,
    RUNTIME_ERROR_PERMANENT,
    RUNTIME_ERROR_PROVIDER_INIT,
    RUNTIME_ERROR_TIMEOUT,
    RUNTIME_ERROR_TRANSIENT,
    RUNTIME_ERROR_UNREACHABLE,
    RuntimeErrorClassification,
)

try:  # botocore comes with the declared boto3; only the Bedrock provider raises its types.
    from botocore import exceptions as botocore_exceptions
except ImportError:  # pragma: no cover - boto3 is a base dependency
    botocore_exceptions = None

_TRANSIENT_ERROR_TOKENS = (
    "429",
    "502",
    "503",
    "504",
    "rate limit",
    "temporar",
    "service unavailable",
    "overloaded",
)
_CONTEXT_PRESSURE_TOKENS = (
    "context window",
    "context length",
    "context limit",
    "too many tokens",
    "prompt is too long",
    "maximum context",
    "input too long",
    "token limit",
)
_MALFORMED_RESPONSE_TOKENS = (
    "invalid json",
    "non-object json",
    "missing choices",
    "missing message",
    "malformed",
    "invalid response payload",
    "invalid stream chunk",
    "invalid json stream chunks",
)


def _botocore_types(*names: str) -> tuple[type[BaseException], ...]:
    if botocore_exceptions is None:
        return ()
    return tuple(getattr(botocore_exceptions, name) for name in names)


# Transport exception types, checked in this order: ``httpx.ConnectTimeout`` is a timeout before it is a connect
# failure, and botocore's timeouts subclass its connection errors.
_TIMEOUT_EXCEPTION_TYPES = (
    TimeoutError,
    httpx.TimeoutException,
    *_botocore_types("ConnectTimeoutError", "ReadTimeoutError"),
)
_UNREACHABLE_EXCEPTION_TYPES = (
    ConnectionRefusedError,
    ConnectionAbortedError,
    socket.gaierror,
    httpx.ConnectError,
    httpx.ProxyError,
    *_botocore_types("EndpointConnectionError", "ProxyConnectionError"),
)
# The connection was established and then broke: the next request may succeed.
_TRANSIENT_EXCEPTION_TYPES = (
    ConnectionResetError,
    BrokenPipeError,
    httpx.RemoteProtocolError,
    httpx.ReadError,
    httpx.WriteError,
    httpx.CloseError,
    *_botocore_types("ConnectionClosedError"),
)


def _message_matches(exc: Exception, tokens: tuple[str, ...]) -> bool:
    message = str(exc or "").strip().lower()
    return any(token in message for token in tokens)


def transport_error_class(exc: BaseException) -> str | None:
    if isinstance(exc, _TIMEOUT_EXCEPTION_TYPES):
        return RUNTIME_ERROR_TIMEOUT
    if isinstance(exc, _UNREACHABLE_EXCEPTION_TYPES):
        return RUNTIME_ERROR_UNREACHABLE
    if isinstance(exc, _TRANSIENT_EXCEPTION_TYPES):
        return RUNTIME_ERROR_TRANSIENT
    return None


def _declared_source(exc: Exception) -> str:
    source = getattr(exc, "runtime_error_class_source", CLASSIFICATION_SOURCE_EXPLICIT)
    return source if source in PROVIDER_ERROR_CLASS_SOURCES else CLASSIFICATION_SOURCE_EXPLICIT


def classify_runtime_error(exc: Exception, *, provider_init: bool = False) -> RuntimeErrorClassification:
    explicit_class = str(getattr(exc, "runtime_error_class", "") or "").strip()
    if explicit_class in RUNTIME_ERROR_CLASSES:
        return RuntimeErrorClassification(explicit_class, _declared_source(exc))
    transport_class = transport_error_class(exc)
    if transport_class in (RUNTIME_ERROR_TIMEOUT, RUNTIME_ERROR_UNREACHABLE):
        return RuntimeErrorClassification(transport_class, CLASSIFICATION_SOURCE_EXCEPTION_TYPE)
    if provider_init:
        return RuntimeErrorClassification(RUNTIME_ERROR_PROVIDER_INIT, CLASSIFICATION_SOURCE_DEFAULT)
    if isinstance(exc, json.JSONDecodeError):
        return RuntimeErrorClassification(RUNTIME_ERROR_MALFORMED_RESPONSE, CLASSIFICATION_SOURCE_EXCEPTION_TYPE)
    if transport_class == RUNTIME_ERROR_TRANSIENT:
        return RuntimeErrorClassification(RUNTIME_ERROR_TRANSIENT, CLASSIFICATION_SOURCE_EXCEPTION_TYPE)
    if _message_matches(exc, _CONTEXT_PRESSURE_TOKENS):
        return RuntimeErrorClassification(RUNTIME_ERROR_CONTEXT_PRESSURE, CLASSIFICATION_SOURCE_MESSAGE_PATTERN)
    if _message_matches(exc, _MALFORMED_RESPONSE_TOKENS):
        return RuntimeErrorClassification(RUNTIME_ERROR_MALFORMED_RESPONSE, CLASSIFICATION_SOURCE_MESSAGE_PATTERN)
    if _message_matches(exc, _TRANSIENT_ERROR_TOKENS):
        return RuntimeErrorClassification(RUNTIME_ERROR_TRANSIENT, CLASSIFICATION_SOURCE_MESSAGE_PATTERN)
    return RuntimeErrorClassification(RUNTIME_ERROR_PERMANENT, CLASSIFICATION_SOURCE_DEFAULT)


__all__ = ["classify_runtime_error", "transport_error_class"]
