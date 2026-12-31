"""What an answer proves about an external write: a closed list of refusals shows it never left the platform."""

from __future__ import annotations

import hashlib
from typing import Any

from ..execution_authority import ACCESS_REVOKED
from .dispatch import CLASS_NOT_CONFIGURED, ToolOutcome

# 408 and 499 end a request the target may already be working on.
_UNCLEAR_CLIENT_STATUSES = frozenset({408, 499})
_DENIED = "denied_by_policy"
# The gates every tool call passes before it is dispatched (``tools.registry_governance``, ``tools.registry_dispatch``).
_GATE_POLICIES = frozenset({
    "agent_tool_surface", "agent_tools_deny", "chat_write_plan", "classification_policy", "coding_delivery_gate",
    "connection_grant", "connection_routing", "connector_activation", "mcp_access_policy", "mcp_capability_policy",
    "mcp_resource_policy", "project_read_only_tools", "project_tool_policy", "project_tool_policy_explicit_allow",
    "rest_api_grants", "run_capability", "service_only_connector", "tool_governance_metadata", "tool_name",
    "work_role",
})
_REFUSED_BY = frozenset({("approval_required", "tool_approval_gate"), ("inactive_server", "mcp_access_policy"),
                         ("provider_unavailable", "circuit_breaker")})
_REFUSED_FOR = frozenset({("unknown_tool", "not_registered"), ("invalid_name", "invalid_mcp_tool_name"),
                          ("credential", "mcp_credential_missing"),
                          ("provider_failure", "mcp_package_not_installed")})
_RUN_REFUSALS = frozenset({ACCESS_REVOKED, "policy_denied"})
_REST_OWNER = "dynamic_rest"
_REST_REFUSALS = frozenset({"invalid_arguments", "no_connection", "auth_config", "csrf_fetch_failed",
                             "egress_refused"})
_CONNECTOR = "connector"
_SCM_DENIALS = frozenset({"repository_read_only", "repository_not_allowed", "repository_operation_denied"})


def _refused_status(status: Any) -> bool:
    return type(status) is int and 400 <= status < 500 and status not in _UNCLEAR_CLIENT_STATUSES


def _rest_refusal(result: dict[str, Any], reason: Any) -> bool:
    call = result.get("run")
    status = call.get("http_status") if isinstance(call, dict) else None
    if reason == "http_error":
        return _refused_status(status)
    return reason in _REST_REFUSALS and status is None


def _refused_by_target(result: dict[str, Any], execution: Any) -> bool:
    if not _refused_status(result["status_code"]):
        return False
    if execution is None:
        return bool(result.get("error"))
    owner = execution.get("owner") if isinstance(execution, dict) else None
    # Any other tool may report the status of something else than the write.
    owner_type = owner.get("owner_type") if isinstance(owner, dict) else None
    return owner_type == _CONNECTOR or (owner_type == _REST_OWNER and _rest_refusal(result, execution.get("reason")))


def _denied_by_scm_connector(result: dict[str, Any], execution: Any) -> bool:
    owner = execution.get("owner") if isinstance(execution, dict) else None
    if not isinstance(owner, dict) or (owner.get("owner_type"), owner.get("connector")) != (_CONNECTOR, "bitbucket"):
        return False
    status = result.get("status_code")
    if status is None:
        return result.get("code") in _SCM_DENIALS
    return type(status) is int and status == 0 and result.get("deployment") == "cloud"


def never_sent(outcome: ToolOutcome) -> bool:
    if outcome.ok:
        return False
    result = outcome.result
    if not result:
        # Dispatch refuses a missing working copy without an answer; an exception of the call has another class.
        return outcome.failure_class == CLASS_NOT_CONFIGURED
    execution = result.get("tool_execution")
    if _denied_by_scm_connector(result, execution):
        return True
    if result.get("status_code") is not None:
        return _refused_by_target(result, execution)
    if not isinstance(execution, dict):
        return False
    category, reason, policy = (execution.get(key) for key in ("category", "reason", "policy"))
    if category is None:
        return reason in _RUN_REFUSALS
    if category == _DENIED:
        return policy in _GATE_POLICIES
    if (category, policy) in _REFUSED_BY or (category, reason) in _REFUSED_FOR:
        return True
    owner = execution.get("owner")
    return isinstance(owner, dict) and owner.get("owner_type") == _REST_OWNER and _rest_refusal(result, reason)


def accepted(outcome: ToolOutcome, receipt_key: str | None) -> bool:
    if not outcome.ok or outcome.result.get("success") is False:
        return False
    return receipt_key is None or bool(outcome.result.get(receipt_key))


__all__ = ["accepted", "never_sent"]


_RECEIPT_FIELDS = ("ticket_id", "comment_id", "url", "status")


def content_digest(content: str | None) -> str | None:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32] if content else None


def other_content(intent: dict[str, Any], digest: str | None) -> bool:
    return bool(digest and intent.get("content") and intent["content"] != digest)


def receipt_of(outcome: ToolOutcome) -> dict[str, Any]:
    return {key: outcome.result[key] for key in _RECEIPT_FIELDS if outcome.result.get(key) is not None}
