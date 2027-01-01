"""Bounded, redacted values for the audit row of a tool run (database queries and REST calls)."""

from __future__ import annotations

import re
from typing import Any

MAX_AUDIT_ROWS = 5
MAX_AUDIT_FIELDS = 20
MAX_AUDIT_STRING_LENGTH = 300
MAX_ERROR_LENGTH = 500

_SECRET_KEY_MARKERS = ("api_key", "authorization", "dsn", "password", "secret", "token")
_URL_CREDENTIALS = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^@\s/]+@")
_SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization:\s*bearer\s+)[^\s,;]+"),
    re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(access[_-]?token\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(token\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(password\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(secret\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(connection[_-]?string\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"\b(ghp|github_pat|glpat|sk)-?[A-Za-z0-9_]{8,}\b"),
]


def redacted_run_error(value: Any, *, max_length: int = MAX_ERROR_LENGTH) -> str:
    sanitized = " ".join(str(value or "").replace("\n", " ").replace("\r", " ").split())
    sanitized = _URL_CREDENTIALS.sub(r"\1[redacted]@", sanitized)
    for pattern in _SECRET_PATTERNS:
        sanitized = pattern.sub(r"\1[redacted]", sanitized)
    if len(sanitized) > max_length:
        return f"{sanitized[: max_length - 3]}..."
    return sanitized


def redacted_audit_value(value: Any, *, depth: int = 0) -> Any:
    if depth > 3:
        return "[truncated]"
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for index, (key, nested) in enumerate(value.items()):
            if index >= MAX_AUDIT_FIELDS:
                result["truncated_fields"] = True
                break
            key_text = str(key)
            lowered_key = key_text.lower()
            if any(marker in lowered_key for marker in _SECRET_KEY_MARKERS):
                result[key_text] = "[redacted]"
            else:
                result[key_text] = redacted_audit_value(nested, depth=depth + 1)
        return result
    if isinstance(value, list):
        return [redacted_audit_value(item, depth=depth + 1) for item in value[:MAX_AUDIT_ROWS]]
    if isinstance(value, str):
        return redacted_run_error(value, max_length=MAX_AUDIT_STRING_LENGTH)
    if isinstance(value, int | float | bool) or value is None:
        return value
    return redacted_run_error(str(value), max_length=MAX_AUDIT_STRING_LENGTH)
