"""Stored runtime setting values normalized per section: limits, execution, session workspace, security, artifacts."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from app.services.config_contracts.bounds import bounded_float, bounded_int
from app.services.config_contracts.office_templates import merge_office_template_libraries
from app.services.config_contracts.session_workspace import (
    DEFAULT_SYNC_EXCLUDED_DIRS,
    DEFAULT_SYNC_EXCLUDED_GLOBS,
    DEFAULT_SYNC_MAX_FILE_COUNT,
    normalize_workspace_storage_backend,
    normalize_workspace_storage_prefix,
)
from app.services.system_config import constants as limits

RawValues = Mapping[str, str | None]


def _is_enabled(value: str | None) -> bool:
    return str(value or "false").strip().lower() in {"1", "true", "yes", "on"}


def _text(value: str | None) -> str:
    return str(value or "").strip()


def _json_or_none(value: str | None) -> Any:
    try:
        return json.loads(value) if value else None
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def trace_limit_settings(raw: RawValues) -> dict[str, Any]:
    return {
        "approx_chars_per_token": bounded_int(
            raw["approx_chars_per_token"],
            default=limits.DEFAULT_APPROX_CHARS_PER_TOKEN,
            minimum=limits.MIN_APPROX_CHARS_PER_TOKEN,
            maximum=limits.MAX_APPROX_CHARS_PER_TOKEN,
        ),
        "trace_max_string": bounded_int(
            raw["trace_max_string"],
            default=limits.DEFAULT_TRACE_MAX_STRING,
            minimum=limits.MIN_TRACE_MAX_STRING,
            maximum=limits.MAX_TRACE_MAX_STRING,
        ),
        "trace_max_list_items": bounded_int(
            raw["trace_max_list_items"],
            default=limits.DEFAULT_TRACE_MAX_LIST_ITEMS,
            minimum=limits.MIN_TRACE_MAX_LIST_ITEMS,
            maximum=limits.MAX_TRACE_MAX_LIST_ITEMS,
        ),
        "trace_max_dict_items": bounded_int(
            raw["trace_max_dict_items"],
            default=limits.DEFAULT_TRACE_MAX_DICT_ITEMS,
            minimum=limits.MIN_TRACE_MAX_DICT_ITEMS,
            maximum=limits.MAX_TRACE_MAX_DICT_ITEMS,
        ),
        "saved_script_max_output_chars": bounded_int(
            raw["saved_script_max_output_chars"],
            default=limits.DEFAULT_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
            minimum=limits.MIN_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
            maximum=limits.MAX_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
        ),
    }


def request_settings(raw: RawValues) -> dict[str, Any]:
    return {
        "runtime_request_timeout_seconds": bounded_int(
            raw["runtime_request_timeout_seconds"],
            default=limits.DEFAULT_RUNTIME_REQUEST_TIMEOUT_SECONDS,
            minimum=limits.MIN_RUNTIME_REQUEST_TIMEOUT_SECONDS,
            maximum=limits.MAX_RUNTIME_REQUEST_TIMEOUT_SECONDS,
        ),
        "auth_oidc_only": _is_enabled(raw["auth_oidc_only"]),
        "runtime_unreachable_retry_max_retries": bounded_int(
            raw["runtime_unreachable_retry_max_retries"],
            default=limits.DEFAULT_RUNTIME_UNREACHABLE_RETRY_MAX_RETRIES,
            minimum=0,
            maximum=10,
        ),
        "runtime_unreachable_retry_pause_seconds": bounded_int(
            raw["runtime_unreachable_retry_pause_seconds"],
            default=limits.DEFAULT_RUNTIME_UNREACHABLE_RETRY_PAUSE_SECONDS,
            minimum=0,
            maximum=60,
        ),
        # Passed through raw (trimmed only). Empty means "not governed": the
        # engine then applies the per-driver default, and a stored value outside
        # the closed mode set must stay visible as invalid instead of being
        # normalized into the permissive mode here.
        "runtime_fallback_mode": _text(raw["runtime_fallback_mode"]),
        "agent_session_cost_limit_usd": bounded_float(
            raw["agent_session_cost_limit_usd"],
            default=limits.DEFAULT_AGENT_SESSION_COST_LIMIT_USD,
            minimum=0.0,
            maximum=1000000.0,
        ),
        "agent_request_cost_limit_usd": bounded_float(
            raw["agent_request_cost_limit_usd"],
            default=limits.DEFAULT_AGENT_REQUEST_COST_LIMIT_USD,
            minimum=0.0,
            maximum=1000000.0,
        ),
    }


def _stored_choice(value: str | None, *, default: str) -> str:
    # Only an absent row is the default; a stored empty value stays visible as invalid.
    return default if value is None else value.strip().lower()


def execution_runtime_settings(raw: RawValues) -> dict[str, Any]:
    sandbox_mode = _stored_choice(
        raw["execution_runtime_sandbox_mode"], default=limits.DEFAULT_EXECUTION_RUNTIME_SANDBOX_MODE
    )
    return {
        "execution_runtime_provider": _stored_choice(
            raw["execution_runtime_provider"], default=limits.DEFAULT_EXECUTION_RUNTIME_PROVIDER
        ),
        "execution_runtime_docker_image": raw["execution_runtime_docker_image"]
        or limits.DEFAULT_EXECUTION_RUNTIME_DOCKER_IMAGE,
        "execution_runtime_docker_network_mode": _stored_choice(
            raw["execution_runtime_docker_network_mode"], default=limits.DEFAULT_EXECUTION_RUNTIME_NETWORK_MODE
        ),
        "execution_runtime_allow_host_fallback": sandbox_mode != "hard"
        and _is_enabled(raw["execution_runtime_allow_host_fallback"]),
        "execution_runtime_sandbox_mode": sandbox_mode,
        "execution_runtime_docker_memory_mb": bounded_int(
            raw["execution_runtime_docker_memory_mb"],
            default=limits.DEFAULT_EXECUTION_RUNTIME_DOCKER_MEMORY_MB,
            minimum=128,
            maximum=8192,
        ),
        "execution_runtime_docker_pids_limit": bounded_int(
            raw["execution_runtime_docker_pids_limit"],
            default=limits.DEFAULT_EXECUTION_RUNTIME_DOCKER_PIDS_LIMIT,
            minimum=32,
            maximum=4096,
        ),
    }


def session_workspace_settings(raw: RawValues) -> dict[str, Any]:
    return {
        "session_workspace_base_dir": _text(raw["session_workspace_base_dir"]),
        "session_workspace_max_age_hours": bounded_int(
            raw["session_workspace_max_age_hours"],
            default=limits.DEFAULT_SESSION_WORKSPACE_MAX_AGE_HOURS,
            minimum=0,
            maximum=24 * 365,
        ),
        "session_workspace_storage_backend": normalize_workspace_storage_backend(
            raw["session_workspace_storage_backend"]
        ),
        "session_workspace_storage_bucket": _text(raw["session_workspace_storage_bucket"]),
        "session_workspace_storage_prefix": normalize_workspace_storage_prefix(raw["session_workspace_storage_prefix"]),
        "session_workspace_sync_excluded_dirs": _text(raw["session_workspace_sync_excluded_dirs"]),
        "session_workspace_sync_default_excluded_dirs": sorted(DEFAULT_SYNC_EXCLUDED_DIRS),
        "session_workspace_sync_excluded_globs": _text(raw["session_workspace_sync_excluded_globs"]),
        "session_workspace_sync_default_excluded_globs": sorted(DEFAULT_SYNC_EXCLUDED_GLOBS),
        "session_workspace_sync_max_file_size_bytes": bounded_int(
            raw["session_workspace_sync_max_file_size_bytes"],
            default=0,
            minimum=0,
            maximum=1024 * 1024 * 1024,
        ),
        "session_workspace_sync_max_file_count": bounded_int(
            raw["session_workspace_sync_max_file_count"],
            default=DEFAULT_SYNC_MAX_FILE_COUNT,
            minimum=0,
            maximum=100000,
        ),
        "office_template_library": merge_office_template_libraries(_json_or_none(raw["office_template_library"])),
    }


def _security_analyzer_chain(value: str | None) -> list[str]:
    parsed = _json_or_none(value)
    chain = [str(item).strip() for item in parsed if str(item).strip()] if isinstance(parsed, list) else []
    return chain or list(limits.DEFAULT_SECURITY_ANALYZER_CHAIN)


def security_analyzer_settings(raw: RawValues) -> dict[str, Any]:
    return {
        # Live, not runtime routing: the llm_risk security analyzer's model
        # (services/security_analyzer/llm_risk).
        "security_review_model": raw["security_review_model"] or "",
        "llm_security_analyzer_timeout_seconds": bounded_int(
            raw["llm_security_analyzer_timeout_seconds"],
            default=limits.DEFAULT_LLM_SECURITY_ANALYZER_TIMEOUT_SECONDS,
            minimum=1,
            maximum=60,
        ),
        "llm_security_analyzer_review_threshold": bounded_int(
            raw["llm_security_analyzer_review_threshold"],
            default=limits.DEFAULT_LLM_SECURITY_ANALYZER_REVIEW_THRESHOLD,
            minimum=0,
            maximum=100,
        ),
        "llm_security_analyzer_deny_threshold": bounded_int(
            raw["llm_security_analyzer_deny_threshold"],
            default=limits.DEFAULT_LLM_SECURITY_ANALYZER_DENY_THRESHOLD,
            minimum=0,
            maximum=100,
        ),
        "security_analyzer_chain": _security_analyzer_chain(raw["security_analyzer_chain"]),
    }


def artifact_store_settings(raw: RawValues) -> dict[str, Any]:
    return {
        "artifact_store_backend": str(raw["artifact_store_backend"] or "filesystem").strip().lower(),
        "artifact_store_bucket": _text(raw["artifact_store_bucket"]),
        "artifact_store_prefix": _text(raw["artifact_store_prefix"]).strip("/"),
        "artifact_store_s3_region": _text(raw["artifact_store_s3_region"]),
        "artifact_store_s3_endpoint_url": _text(raw["artifact_store_s3_endpoint_url"]),
    }


__all__ = [
    "artifact_store_settings",
    "execution_runtime_settings",
    "request_settings",
    "security_analyzer_settings",
    "session_workspace_settings",
    "trace_limit_settings",
]
