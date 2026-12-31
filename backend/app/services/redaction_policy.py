"""Shared redaction policy for secret-bearing retained-backend payloads."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from ..secret_text import (
    REDACTED_SECRET,
    SENSITIVE_VALUE_PREFIXES,
    looks_like_secret_value,
    redact_embedded_credentials,
    redact_secret_text,
)

SENSITIVE_KEY_MARKERS = (
    "access_key",
    "access_token",
    "api_key",
    "apikey",
    "auth_header",
    "auth_token",
    "authorization",
    "bearer",
    "bearer_token",
    "client_secret",
    "cookie",
    "credential",
    "encrypted_token",
    "id_token",
    "password",
    "private_key",
    "refresh_token",
    "secret",
    "secret_ref",
    "session_token",
    "token_secret",
)

# Setting names whose value is a secret, judged by the name's last word (``KeystorePass``,
# ``db.password``, ``Kennwort``, ``api-key``); camelCase, snake_case, kebab-case and dots all split.
SECRET_SETTING_LAST_WORDS = frozenset(
    {
        "apikey", "credential", "credentials", "kennwort", "pass", "passphrase", "passwd", "password",
        "passwort", "pin", "pwd", "secret", "token",
    }
)
_KEY_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_KEY_WORD_SPLIT = re.compile(r"[^A-Za-z0-9]+")


def is_sensitive_key(key: str) -> bool:
    normalized = str(key or "").strip().lower().replace("-", "_")
    if normalized == "token" or normalized.endswith("_token"):
        return True
    return any(marker in normalized for marker in SENSITIVE_KEY_MARKERS)


def setting_key_words(key: str) -> list[str]:
    split = _KEY_WORD_BOUNDARY.sub("_", str(key or ""))
    return [word.lower() for word in _KEY_WORD_SPLIT.split(split) if word]


def is_secret_setting_key(key: str) -> bool:
    # By name only.
    words = setting_key_words(key)
    if not words:
        return False
    if words[-1] in SECRET_SETTING_LAST_WORDS or "".join(words[-2:]) in SECRET_SETTING_LAST_WORDS:
        return True
    return is_sensitive_key(key) or is_sensitive_key("_".join(words))


def is_secret_setting(key: str, value: Any) -> bool:
    return is_secret_setting_key(key) or looks_like_secret_value(value)


def redact_secret_payload(
    value: Any,
    *,
    key_hint: str = "",
    max_string_length: int | None = None,
    redact_secret_like_strings: bool = True,
) -> Any:
    if is_sensitive_key(key_hint):
        return REDACTED_SECRET
    if isinstance(value, Mapping):
        return {
            str(key): redact_secret_payload(
                item,
                key_hint=str(key),
                max_string_length=max_string_length,
                redact_secret_like_strings=redact_secret_like_strings,
            )
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [
            redact_secret_payload(
                item,
                key_hint=key_hint,
                max_string_length=max_string_length,
                redact_secret_like_strings=redact_secret_like_strings,
            )
            for item in value
        ]
    if isinstance(value, str):
        if redact_secret_like_strings and looks_like_secret_value(value):
            return REDACTED_SECRET
        if max_string_length is not None and len(value) > max_string_length:
            return f"{value[:max_string_length]}..."
    return value


def redaction_matrix() -> dict[str, dict[str, str]]:
    return {
        "admin_api": {
            "owner": "backend/app/services/admin",
            "entry_point": "sanitize_admin_audit_value",
            "rule": "redact secret keys and secret-looking values before audit persistence",
        },
        "chat_ui": {
            "owner": "chat-facing API serializers",
            "entry_point": "surface-specific serializers using redaction_policy",
            "rule": "public payloads expose markers or references, never raw secret values",
        },
        "provider_metadata": {
            "owner": "backend/app/services/provider",
            "entry_point": "redact_provider_public_metadata",
            "rule": "redact nested provider credential metadata before admin exposure",
        },
        "tool_results": {
            "owner": "backend/app/tool_contracts/results.py",
            "entry_point": "safe_tool_error_message",
            "rule": "normalize bounded model-visible errors and redact credential-bearing text",
        },
        "source_control_evidence": {
            "owner": "backend/app/services/source_control",
            "entry_point": "sanitize_source_control_payload",
            "rule": "drop forbidden fields and redact credential-bearing provider output",
        },
        "speech": {
            "owner": "backend/app/services/stt and backend/app/services/tts",
            "entry_point": "speech API routes and provider resolution services",
            "rule": "redact provider errors before audit, logs, and HTTP responses; never log transcript/audio content",
        },
        "logs": {
            "owner": "backend/app/services/observability/logging.py",
            "entry_point": "JsonLogFormatter",
            "rule": "redact messages, exceptions, and structured extra metadata before JSON serialization",
        },
    }


__all__ = [
    "REDACTED_SECRET",
    "SECRET_SETTING_LAST_WORDS",
    "SENSITIVE_KEY_MARKERS",
    "SENSITIVE_VALUE_PREFIXES",
    "is_secret_setting",
    "is_secret_setting_key",
    "is_sensitive_key",
    "looks_like_secret_value",
    "redact_embedded_credentials",
    "redact_secret_payload",
    "redact_secret_text",
    "redaction_matrix",
    "setting_key_words",
]
