"""Shared constants for system configuration settings."""

from __future__ import annotations

from app import provider_policy

from ...connector_registry import provider_modules
from ...runtime_limits import (
    DEFAULT_APPROX_CHARS_PER_TOKEN,
    DEFAULT_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    DEFAULT_TRACE_MAX_DICT_ITEMS,
    DEFAULT_TRACE_MAX_LIST_ITEMS,
    DEFAULT_TRACE_MAX_STRING,
    MAX_APPROX_CHARS_PER_TOKEN,
    MAX_COMPLETION_TOKENS,
    MAX_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    MAX_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    MAX_TRACE_MAX_DICT_ITEMS,
    MAX_TRACE_MAX_LIST_ITEMS,
    MAX_TRACE_MAX_STRING,
    MIN_APPROX_CHARS_PER_TOKEN,
    MIN_COMPLETION_TOKENS,
    MIN_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    MIN_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    MIN_TRACE_MAX_DICT_ITEMS,
    MIN_TRACE_MAX_LIST_ITEMS,
    MIN_TRACE_MAX_STRING,
)
from ...tool_contracts.catalog import TOOL_NAMES_BY_DOMAIN

AGENT_AUTH_LOGIN_MODE_KEY = "agent.auth_login_mode"
AGENT_APPROX_CHARS_PER_TOKEN_KEY = "agent.approx_chars_per_token"
AGENT_TRACE_MAX_STRING_KEY = "agent.trace_max_string"
AGENT_TRACE_MAX_LIST_ITEMS_KEY = "agent.trace_max_list_items"
AGENT_TRACE_MAX_DICT_ITEMS_KEY = "agent.trace_max_dict_items"
AGENT_SAVED_SCRIPT_MAX_OUTPUT_CHARS_KEY = "agent.saved_script_max_output_chars"
AGENT_RUNTIME_REQUEST_TIMEOUT_SECONDS_KEY = "agent.runtime_request_timeout_seconds"
AGENT_RUNTIME_UNREACHABLE_RETRY_MAX_RETRIES_KEY = "agent.runtime_unreachable_retry_max_retries"
AGENT_RUNTIME_UNREACHABLE_RETRY_PAUSE_SECONDS_KEY = "agent.runtime_unreachable_retry_pause_seconds"
AGENT_RUNTIME_FALLBACK_MODE_KEY = "agent.runtime_fallback_mode"
AGENT_SESSION_COST_LIMIT_USD_KEY = "agent.session_cost_limit_usd"
AGENT_REQUEST_COST_LIMIT_USD_KEY = "agent.request_cost_limit_usd"
AGENT_TOOL_DOMAIN_CONFIG_KEY = "agent.tool_domain_config"
AGENT_EXECUTION_RUNTIME_PROVIDER_KEY = "agent.execution_runtime_provider"
AGENT_EXECUTION_RUNTIME_DOCKER_IMAGE_KEY = "agent.execution_runtime_docker_image"
AGENT_EXECUTION_RUNTIME_DOCKER_NETWORK_MODE_KEY = "agent.execution_runtime_docker_network_mode"
AGENT_EXECUTION_RUNTIME_ALLOW_HOST_FALLBACK_KEY = "agent.execution_runtime_allow_host_fallback"
AGENT_EXECUTION_RUNTIME_SANDBOX_MODE_KEY = "agent.execution_runtime_sandbox_mode"
AGENT_EXECUTION_RUNTIME_DOCKER_MEMORY_MB_KEY = "agent.execution_runtime_docker_memory_mb"
AGENT_EXECUTION_RUNTIME_DOCKER_PIDS_LIMIT_KEY = "agent.execution_runtime_docker_pids_limit"
AGENT_WORKER_TRUST_DELTAS_KEY = "agent.worker_trust_deltas"
AGENT_SESSION_WORKSPACE_BASE_DIR_KEY = "agent.session_workspace_base_dir"
AGENT_SESSION_WORKSPACE_MAX_AGE_HOURS_KEY = "agent.session_workspace_max_age_hours"
AGENT_SESSION_WORKSPACE_STORAGE_BACKEND_KEY = "agent.session_workspace_storage_backend"
AGENT_SESSION_WORKSPACE_STORAGE_BUCKET_KEY = "agent.session_workspace_storage_bucket"
AGENT_SESSION_WORKSPACE_STORAGE_PREFIX_KEY = "agent.session_workspace_storage_prefix"
AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_DIRS_KEY = "agent.session_workspace_sync_excluded_dirs"
AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_GLOBS_KEY = "agent.session_workspace_sync_excluded_globs"
AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_SIZE_BYTES_KEY = "agent.session_workspace_sync_max_file_size_bytes"
AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_COUNT_KEY = "agent.session_workspace_sync_max_file_count"
AGENT_DISK_HYGIENE_CORP_IDENTITY_CACHE_MIN_AGE_HOURS_KEY = "agent.disk_hygiene.corp_identity_cache_min_age_hours"
AGENT_DISK_HYGIENE_OFFICE_IMPORT_STALE_MIN_AGE_HOURS_KEY = "agent.disk_hygiene.office_import_stale_min_age_hours"
AGENT_WORKER_TRUST_DELTA_SUCCESS_KEY = "agent.worker_trust_delta.success"
AGENT_WORKER_TRUST_DELTA_FAILURE_KEY = "agent.worker_trust_delta.failure"
AGENT_WORKER_TRUST_DELTA_UNNECESSARY_ESCALATION_KEY = "agent.worker_trust_delta.unnecessary_escalation"
AGENT_WORKER_TRUST_DELTA_CORRECT_ESCALATION_KEY = "agent.worker_trust_delta.correct_escalation"
AGENT_WORKER_TRUST_DELTA_HUMAN_OVERRIDDEN_KEY = "agent.worker_trust_delta.human_overridden"
AGENT_WORKER_TRUST_DELTA_HUMAN_APPROVED_KEY = "agent.worker_trust_delta.human_approved"
AGENT_OFFICE_TEMPLATE_LIBRARY_KEY = "agent.office_template_library"
AGENT_SECURITY_ANALYZER_CHAIN_KEY = "agent.security_analyzer_chain"
AGENT_LLM_SECURITY_ANALYZER_TIMEOUT_SECONDS_KEY = "agent.llm_security_analyzer_timeout_seconds"
AGENT_LLM_SECURITY_ANALYZER_REVIEW_THRESHOLD_KEY = "agent.llm_security_analyzer_review_threshold"
AGENT_LLM_SECURITY_ANALYZER_DENY_THRESHOLD_KEY = "agent.llm_security_analyzer_deny_threshold"
ARTIFACT_STORE_BACKEND_KEY = "artifact_store.backend"
ARTIFACT_STORE_BUCKET_KEY = "artifact_store.bucket"
ARTIFACT_STORE_PREFIX_KEY = "artifact_store.prefix"
ARTIFACT_STORE_S3_REGION_KEY = "artifact_store.s3_region"
ARTIFACT_STORE_S3_ENDPOINT_URL_KEY = "artifact_store.s3_endpoint_url"

DEFAULT_EXECUTION_RUNTIME_PROVIDER = "host"
DEFAULT_EXECUTION_RUNTIME_DOCKER_IMAGE = "python:3.11-slim"
DEFAULT_EXECUTION_RUNTIME_NETWORK_MODE = "none"
DEFAULT_EXECUTION_RUNTIME_SANDBOX_MODE = "compat"
DEFAULT_EXECUTION_RUNTIME_DOCKER_MEMORY_MB = 512
DEFAULT_EXECUTION_RUNTIME_DOCKER_PIDS_LIMIT = 256
DEFAULT_SESSION_WORKSPACE_MAX_AGE_HOURS = 24
DEFAULT_DISK_HYGIENE_CORP_IDENTITY_CACHE_MIN_AGE_HOURS = 24
DEFAULT_DISK_HYGIENE_OFFICE_IMPORT_STALE_MIN_AGE_HOURS = 72
DEFAULT_SECURITY_ANALYZER_CHAIN = ["exec_policy", "secret_access", "command_guardrail"]
DEFAULT_LLM_SECURITY_ANALYZER_TIMEOUT_SECONDS = 8
DEFAULT_LLM_SECURITY_ANALYZER_REVIEW_THRESHOLD = 40
DEFAULT_LLM_SECURITY_ANALYZER_DENY_THRESHOLD = 80
DEFAULT_RUNTIME_UNREACHABLE_RETRY_MAX_RETRIES = 2
DEFAULT_RUNTIME_UNREACHABLE_RETRY_PAUSE_SECONDS = 3
# Defaults must let the work run: a backstop against runaway spend, not a brake on
# normal work. Stored platform or Workspace values stay as they are; runs keep their own budget.
DEFAULT_AGENT_SESSION_COST_LIMIT_USD = 50.0
DEFAULT_AGENT_REQUEST_COST_LIMIT_USD = 10.0

_DEFAULT_DOMAIN_TOOL_ALLOWLISTS: dict[str, list[str]] | None = None

# Map domain → keywords that identify tools for that domain.
_DOMAIN_KEYWORDS: dict[str, list[str]] = {
    **{key: [key] for key in provider_policy.selected("WORKSPACE_CREDENTIALS")},
    "bitbucket": ["bitbucket"],
    "observability": ["grafana", "prometheus", "loki"],
    "kubernetes": ["k8s"],
    "mcp": ["mcp"],
    "aws": ["aws_", "_aws_"],
    "azure": ["azure"],
    "gcp": ["gcp"],
}

# The catalog domains whose tool names the keywords are matched against.
_ALLOWLIST_CATALOG_DOMAINS = (
    "connectors",
    *provider_policy.selected("WORKSPACE_CREDENTIALS"),
    "bitbucket",
    "grafana",
    "prometheus",
    "loki",
    "kubernetes",
    "mcp",
)


def get_domain_tool_allowlists() -> dict[str, list[str]]:
    global _DEFAULT_DOMAIN_TOOL_ALLOWLISTS
    if _DEFAULT_DOMAIN_TOOL_ALLOWLISTS is not None:
        return _DEFAULT_DOMAIN_TOOL_ALLOWLISTS

    all_tool_names = {name for domain in _ALLOWLIST_CATALOG_DOMAINS for name in TOOL_NAMES_BY_DOMAIN.get(domain, ())}

    result: dict[str, list[str]] = {}
    for domain, keywords in _DOMAIN_KEYWORDS.items():
        tools = sorted(
            name for name in all_tool_names
            if any(kw in name for kw in keywords)
        )
        if tools:
            result[domain] = tools

    _DEFAULT_DOMAIN_TOOL_ALLOWLISTS = result
    return result


def _summary_policy():
    allowed = {
        "mcp": [
            "list_mcp_servers",
            "list_mcp_server_tools",
            "call_mcp_server_tool",
            "list_mcp_server_resources",
            "read_mcp_server_resource",
            "list_mcp_server_prompts",
            "get_mcp_server_prompt",
        ]
    }
    domains = {}
    satisfying = {}
    for policy in provider_modules("policy", point="tools.policy").values():
        for domain, names in getattr(policy, "SUMMARY_TOOLS", {}).items():
            allowed.setdefault(domain, []).extend(names)
        for tool, groups in getattr(policy, "SUMMARY_DOMAINS", {}).items():
            domains[tool] = set(groups)
        for domain, names in getattr(policy, "SATISFIES", {}).items():
            satisfying.setdefault(domain, set()).update(names)
    return allowed, domains, satisfying


(DEFAULT_SUMMARY_DOMAIN_TOOL_ALLOWLISTS, DEFAULT_SUMMARY_TOOL_DOMAINS,
 DEFAULT_SUMMARY_DOMAIN_SATISFYING_TOOLS) = _summary_policy()


_TOOL_DOMAIN_EXPORTS = (
    DEFAULT_SUMMARY_DOMAIN_SATISFYING_TOOLS,
    DEFAULT_SUMMARY_DOMAIN_TOOL_ALLOWLISTS,
    DEFAULT_SUMMARY_TOOL_DOMAINS,
)
_RUNTIME_LIMIT_EXPORTS = (
    DEFAULT_APPROX_CHARS_PER_TOKEN,
    DEFAULT_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    DEFAULT_TRACE_MAX_DICT_ITEMS,
    DEFAULT_TRACE_MAX_LIST_ITEMS,
    DEFAULT_TRACE_MAX_STRING,
    MAX_APPROX_CHARS_PER_TOKEN,
    MAX_COMPLETION_TOKENS,
    MAX_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    MAX_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    MAX_TRACE_MAX_DICT_ITEMS,
    MAX_TRACE_MAX_LIST_ITEMS,
    MAX_TRACE_MAX_STRING,
    MIN_APPROX_CHARS_PER_TOKEN,
    MIN_COMPLETION_TOKENS,
    MIN_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    MIN_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    MIN_TRACE_MAX_DICT_ITEMS,
    MIN_TRACE_MAX_LIST_ITEMS,
    MIN_TRACE_MAX_STRING,
)
