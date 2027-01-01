"""The closed runtime error taxonomy and the typed error a provider client raises."""

from __future__ import annotations

from dataclasses import dataclass

RUNTIME_ERROR_TIMEOUT = "timeout"
RUNTIME_ERROR_UNREACHABLE = "unreachable"
RUNTIME_ERROR_PROVIDER_INIT = "provider_init"
RUNTIME_ERROR_CONTEXT_PRESSURE = "context_pressure"
RUNTIME_ERROR_MALFORMED_RESPONSE = "malformed_response"
RUNTIME_ERROR_TRANSIENT = "transient"
RUNTIME_ERROR_PERMANENT = "permanent"
# Governed admission and contract states: only an explicit ``ProviderRuntimeError`` produces them, never a message.
RUNTIME_ERROR_ALIAS_DENIED = "alias_denied"
# This data may not go to this model; ``alias_denied`` means this project may not use this alias.
RUNTIME_ERROR_DATA_POLICY_DENIED = "data_policy_denied"
# A content policy refused the request for what it contains, which is the same for every target.
RUNTIME_ERROR_CONTENT_POLICY_DENIED = "content_policy_denied"
# The Workspace's ``selected_only`` policy does not list the target; the chain continues with the targets it allows.
RUNTIME_ERROR_RUNTIME_NOT_ALLOWED = "runtime_not_allowed"
RUNTIME_ERROR_CONTRACT_VIOLATION = "contract_violation"
RUNTIME_ERROR_FALLBACK_VIOLATION = "fallback_violation"

RUNTIME_ERROR_CLASSES = frozenset(
    {
        RUNTIME_ERROR_TIMEOUT,
        RUNTIME_ERROR_UNREACHABLE,
        RUNTIME_ERROR_PROVIDER_INIT,
        RUNTIME_ERROR_CONTEXT_PRESSURE,
        RUNTIME_ERROR_MALFORMED_RESPONSE,
        RUNTIME_ERROR_TRANSIENT,
        RUNTIME_ERROR_PERMANENT,
        RUNTIME_ERROR_ALIAS_DENIED,
        RUNTIME_ERROR_DATA_POLICY_DENIED,
        RUNTIME_ERROR_CONTENT_POLICY_DENIED,
        RUNTIME_ERROR_RUNTIME_NOT_ALLOWED,
        RUNTIME_ERROR_CONTRACT_VIOLATION,
        RUNTIME_ERROR_FALLBACK_VIOLATION,
    }
)

# The two violations mean a runtime already produced, and billed, an answer that breaks its pinned contract: a retry
# or fallback would buy a second one and hide the defect. A content refusal would repeat at every runtime.
# ``alias_denied`` and ``data_policy_denied`` are deliberately absent: nothing was dispatched, so the chain records
# the denial and continues with admitted targets. That keeps the data off the denied target, not off every target:
# only the governed gateway declares a data-policy class per alias.
NON_FALLBACKABLE_RUNTIME_ERROR_CLASSES = frozenset(
    {
        RUNTIME_ERROR_CONTENT_POLICY_DENIED,
        RUNTIME_ERROR_CONTRACT_VIOLATION,
        RUNTIME_ERROR_FALLBACK_VIOLATION,
    }
)

CLASSIFICATION_SOURCE_EXPLICIT = "explicit"
CLASSIFICATION_SOURCE_EXCEPTION_TYPE = "exception_type"
CLASSIFICATION_SOURCE_MESSAGE_PATTERN = "message_pattern"
CLASSIFICATION_SOURCE_DEFAULT = "default"
# What a ``ProviderRuntimeError`` may declare: its provider set the class, or translated a typed transport exception.
PROVIDER_ERROR_CLASS_SOURCES = frozenset({CLASSIFICATION_SOURCE_EXPLICIT, CLASSIFICATION_SOURCE_EXCEPTION_TYPE})


class ProviderRuntimeError(Exception):
    def __init__(
        self,
        message: str,
        *,
        error_class: str,
        status_code: int | None = None,
        error_class_source: str = CLASSIFICATION_SOURCE_EXPLICIT,
        safe_detail: str = "",
    ):
        super().__init__(message)
        self.safe_detail = safe_detail
        if error_class not in RUNTIME_ERROR_CLASSES:
            raise ValueError(f"Unknown runtime error class: {error_class!r}")
        if error_class_source not in PROVIDER_ERROR_CLASS_SOURCES:
            raise ValueError(f"Unknown runtime error class source: {error_class_source!r}")
        self.runtime_error_class = error_class
        self.runtime_error_class_source = error_class_source
        self.status_code = status_code


# A provider client could not list its models; the message is fixed text that an admin may read.
@dataclass(frozen=True, slots=True)
class ModelCatalogSyncError(RuntimeError):
    sync_state: str
    safe_message: str
    error_class: str = "ModelCatalogSyncError"

    def __str__(self) -> str:
        return self.safe_message


@dataclass(frozen=True, slots=True)
class RuntimeErrorClassification:
    error_class: str
    source: str


__all__ = [
    "CLASSIFICATION_SOURCE_DEFAULT",
    "CLASSIFICATION_SOURCE_EXCEPTION_TYPE",
    "CLASSIFICATION_SOURCE_EXPLICIT",
    "CLASSIFICATION_SOURCE_MESSAGE_PATTERN",
    "NON_FALLBACKABLE_RUNTIME_ERROR_CLASSES",
    "PROVIDER_ERROR_CLASS_SOURCES",
    "RUNTIME_ERROR_ALIAS_DENIED",
    "RUNTIME_ERROR_CLASSES",
    "RUNTIME_ERROR_CONTENT_POLICY_DENIED",
    "RUNTIME_ERROR_CONTEXT_PRESSURE",
    "RUNTIME_ERROR_CONTRACT_VIOLATION",
    "RUNTIME_ERROR_DATA_POLICY_DENIED",
    "RUNTIME_ERROR_FALLBACK_VIOLATION",
    "RUNTIME_ERROR_MALFORMED_RESPONSE",
    "RUNTIME_ERROR_PERMANENT",
    "RUNTIME_ERROR_PROVIDER_INIT",
    "RUNTIME_ERROR_RUNTIME_NOT_ALLOWED",
    "RUNTIME_ERROR_TIMEOUT",
    "RUNTIME_ERROR_TRANSIENT",
    "RUNTIME_ERROR_UNREACHABLE",
    "ModelCatalogSyncError",
    "ProviderRuntimeError",
    "RuntimeErrorClassification",
]
