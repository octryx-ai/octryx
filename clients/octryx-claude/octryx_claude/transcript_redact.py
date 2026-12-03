"""The Mac's secret pass over a transcript line before it leaves for the platform (full transcripts)."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any

from .digest import _SCRIPTS_DIR

SECRET_OUTPUT = "[redacted: output of a secret command or credential file]"
_LOADED: dict[str, Any] = {}
# Secret shapes on top of the shared transcript rules.
_SECRET_SHAPES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\b(AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"(?i)(aws_secret_access_key|secret_access_key|aws_session_token)\s*[=:]\s*\S+"),
    re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bsk-(ant-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key)\s*[=:]\s*\S+"),
]


def redact_shapes(value: Any) -> Any:
    if isinstance(value, str):
        for pattern in _SECRET_SHAPES:
            value = pattern.sub("[redacted]", value)
        return value
    if isinstance(value, list):
        return [redact_shapes(item) for item in value]
    if isinstance(value, dict):
        return {key: redact_shapes(item) for key, item in value.items()}
    return value


def _scripts() -> None:
    scripts = str(_SCRIPTS_DIR)
    if scripts not in sys.path:
        sys.path.append(scripts)


def rules() -> ModuleType:
    if "rules" not in _LOADED:
        _scripts()
        import transcript_secrets  # noqa: PLC0415 - lives outside this package

        _LOADED["rules"] = transcript_secrets
    return _LOADED["rules"]


def _digest_redactor() -> Callable[[str], str] | None:
    if "digest" not in _LOADED:
        _scripts()
        try:
            import mcp_session_ingest_common  # noqa: PLC0415 - lives outside this package

            _LOADED["digest"] = mcp_session_ingest_common.redact
        except Exception:  # noqa: BLE001 - the shared rules and the secret shapes still apply
            _LOADED["digest"] = None
    return _LOADED["digest"]


def redact_text(text: str) -> str:
    text = redact_shapes(rules().redact_text(text))
    digest = _digest_redactor()
    return digest(text) if digest is not None else text


def _strings(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [_strings(item) for item in value]
    if isinstance(value, dict):
        return {key: _strings(item) for key, item in value.items()}
    return value


def secret_source(name: str, tool_input: dict[str, Any]) -> bool:
    return bool(rules().secret_source(name, tool_input))


def redact_line(entry: Any, secret_ids: set[str]) -> Any:
    return _strings(rules().redact_line(entry, secret_ids))


__all__ = ["SECRET_OUTPUT", "redact_line", "redact_text", "rules", "secret_source"]
