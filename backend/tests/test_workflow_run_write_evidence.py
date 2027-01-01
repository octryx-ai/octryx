"""Only a closed list of refusals proves that an external write never left the platform."""

from __future__ import annotations

import pytest

from app.services import agent_tools_deny, classification_tool_policy
from app.services.agent_tool_surface_contract import REFUSAL_POLICY as SURFACE_POLICY
from app.services.mcp_governance.resource_identity import MCP_RESOURCE_POLICY_NAME
from app.services.registered_repositories import REASON_REPOSITORY_READ_ONLY
from app.services.run_capability.chat_write_plan import PLAN_POLICY
from app.services.run_capability.escalation import CAPABILITY_REFUSAL_POLICY
from app.services.work_role_model.grant_checks import POLICY as WORK_ROLE_POLICY
from app.services.workflow_runs.execution_authority import ACCESS_REVOKED
from app.services.workflow_runs.platform.dispatch import (
    CLASS_NOT_CONFIGURED,
    CLASS_TRANSIENT,
    FAILED,
    SUCCEEDED,
    ToolOutcome,
    read_outcome,
)
from app.services.workflow_runs.platform.write_evidence import accepted, never_sent
from app.tools.results import annotate_tool_result_payload
from app.tools.visibility import CONNECTION_GRANT_POLICY, SERVICE_ONLY_POLICY

REST = "rest__crm__create"
SCM = "add_bitbucket_pull_request_comment"
READ_ONLY = {"code": REASON_REPOSITORY_READ_ONLY, "connector": "bitbucket"}
NO_CREDENTIALS = {"status_code": 0, "deployment": "cloud"}


def _annotated(tool="add_jira_comment", payload=None, **record):
    return read_outcome(annotate_tool_result_payload(tool, {"error": "no", **(payload or {})}, **record))


def _rest(code, http_status=None):
    return _annotated(REST, {"code": code, "run": {"http_status": http_status}}, reason=code)


@pytest.mark.parametrize("policy", [
    "tool_name", "tool_governance_metadata", "project_tool_policy", "project_tool_policy_explicit_allow",
    "project_read_only_tools", "connector_activation", "mcp_access_policy", "mcp_capability_policy",
    "connection_routing", "coding_delivery_gate", "rest_api_grants", agent_tools_deny.REFUSAL_POLICY, SURFACE_POLICY,
    classification_tool_policy.POLICY_NAME, MCP_RESOURCE_POLICY_NAME, PLAN_POLICY, CAPABILITY_REFUSAL_POLICY,
    WORK_ROLE_POLICY, CONNECTION_GRANT_POLICY, SERVICE_ONLY_POLICY,
])
def test_a_refusal_of_a_dispatch_gate_proves_it(policy):
    assert never_sent(_annotated(category="denied_by_policy", reason="any", policy=policy))


@pytest.mark.parametrize("outcome", [
    _annotated(category="unknown_tool", reason="not_registered"),
    _annotated("mcp__a", category="invalid_name", reason="invalid_mcp_tool_name"),
    _annotated("mcp__a__b", category="inactive_server", reason="mcp_server_not_connected", policy="mcp_access_policy"),
    _annotated(category="provider_unavailable", reason="open", policy="circuit_breaker"),
    _annotated(payload={"approval_required": True, "approval_status": "unverifiable"},
               category="approval_required", policy="tool_approval_gate"),
    ToolOutcome(FAILED, {"tool_execution": {"status": "denied", "reason": ACCESS_REVOKED}}, "revoked"),
    ToolOutcome(FAILED, {}, "no working copy", failure_class=CLASS_NOT_CONFIGURED),
    *[_rest(code) for code in ("invalid_arguments", "no_connection", "auth_config", "csrf_fetch_failed",
                               "egress_refused")],
])
def test_a_refusal_before_the_call_proves_it(outcome):
    assert never_sent(outcome)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 413, 422, 429])
def test_the_targets_own_refusal_proves_it(status):
    assert never_sent(read_outcome({"error": "no", "status_code": status}))
    assert never_sent(_rest("http_error", status))


@pytest.mark.parametrize("status", [None, True, "400", 200, 302, 408, 499, 500, 502, 503, 504])
def test_any_other_status_is_uncertain(status):
    assert not never_sent(read_outcome({"error": "no", "status_code": status}))
    assert not never_sent(_rest("http_error", status))


@pytest.mark.parametrize("outcome", [
    _annotated(category="execution_error", reason="tool_exception"),
    _annotated("mcp__a__b", category="provider_failure", reason="mcp_tool_timeout"),
    _annotated("mcp__a__b", category="provider_failure", reason="mcp_tool_exception"),
    _annotated("mcp__a__b", category="provider_failure", reason="mcp_tool_execution_failed"),
    _annotated(REST, category="provider_error", reason="rest_tool_execution_failed"),
    _annotated("database_tool_x", category="provider_error", reason="database_tool_execution_failed"),
    _rest("request_failed"), _rest("scope_filter_unavailable", 200), _rest("invalid_arguments", 200),
    _annotated(reason="invalid_arguments"), _annotated(payload={"reason": "denylist"}),
    _annotated(category="denied_by_policy", reason="denylist", policy="of_a_plugin"),
    _annotated(payload={"error": "Unknown tool state after the write"}),
    _annotated(category="plugin_failure", reason=ACCESS_REVOKED),
    read_outcome({"error": "the connection was reset"}), read_outcome({"status": "timeout"}),
    read_outcome({"status": "refused", "reason": "handed_over"}),
    read_outcome({"error": "no", "status_code": 503, "tool_execution": {"reason": ACCESS_REVOKED}}),
    ToolOutcome(FAILED, {}, "TimeoutError", failure_class=CLASS_TRANSIENT),
    ToolOutcome(FAILED, {"tool_execution": "denied"}, "no"),
])
def test_everything_else_is_uncertain(outcome):
    assert not never_sent(outcome)


def test_a_success_never_counts_as_unsent():
    assert not never_sent(ToolOutcome(SUCCEEDED, {"status_code": 400}))


@pytest.mark.parametrize(("result", "receipt_key", "expected"), [
    ({"id": "1"}, None, True), ({"id": "1"}, "id", True), ({}, "id", False), ({"success": True}, None, True),
    ({"success": False, "content": []}, None, False),
])
def test_an_answer_that_denies_its_own_success_is_no_receipt(result, receipt_key, expected):
    assert accepted(ToolOutcome(SUCCEEDED, result), receipt_key) is expected


@pytest.mark.parametrize("payload", [
    READ_ONLY, NO_CREDENTIALS, {**READ_ONLY, "code": "repository_not_allowed"},
    {**READ_ONLY, "code": "repository_operation_denied"},
])
def test_a_local_denial_of_the_scm_connector_proves_it(payload):
    assert never_sent(_annotated(SCM, payload))


@pytest.mark.parametrize(("tool", "payload"), [
    ("mcp__a__b", READ_ONLY), ("mcp__a__b", {"code": "repository_not_allowed"}), ("mcp__a__b", NO_CREDENTIALS), ("nobody_knows", READ_ONLY),
    ("add_jira_comment", READ_ONLY), ("add_jira_comment", NO_CREDENTIALS), (SCM, {"status_code": 0}),
    (SCM, {**NO_CREDENTIALS, "status_code": False}), (SCM, {**READ_ONLY, "status_code": 502}),
    (SCM, {"code": "of_the_target"}), (SCM, {"message": "Repository a/b is not allowed for this project"}),
])
def test_a_denial_of_unknown_origin_proves_nothing(tool, payload):
    assert not never_sent(_annotated(tool, payload))


def test_a_status_proves_a_refusal_only_when_a_connector_reports_its_target():
    answer = {"status_code": 409}
    assert never_sent(_annotated(SCM, answer))
    for tool in ("mcp__a__b", "http_request", "nobody_knows", REST):
        assert not never_sent(_annotated(tool, answer)), tool
    assert not never_sent(read_outcome({"status": "failed", **answer}))
