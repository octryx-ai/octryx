"""The snapshot ``policy_evaluation.runtime`` publishes is the one ``policy_evaluation`` decides on."""

from __future__ import annotations

from collections import deque

import pytest

from app.services.content_detection.custom_definitions import EMPTY_DEFINITIONS
from app.services.policy_evaluation import decision_log, principals, shadow
from app.services.policy_evaluation.engine import CedarRequest, EntityRef
from app.services.policy_evaluation.entities import principal_entities, tool_entity, workspace_entity
from app.services.policy_evaluation.point_query import PointQuery
from app.services.policy_evaluation.request_principal import current_principal, policy_principal_scope
from app.services.policy_evaluation.runtime import (
    PolicyRuntime,
    current_runtime,
    reset_policy_runtime,
    set_policy_runtime,
)
from app.services.policy_evaluation.runtime_state import (
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    RuntimeState,
    current_state,
)
from app.services.policy_mode import active_mode

PERMIT = '@id("platform:tool-permit")\npermit (principal, action == Action::"call_tool", resource);\n'
FORBID = '@id("no-tools")\nforbid (principal, action == Action::"call_tool", resource);\n'


@pytest.fixture(autouse=True)
def _clean_state():
    yield
    reset_policy_runtime()
    shadow.reset_shadow_state()
    decision_log.clear_decision_buffer()


def _query() -> PointQuery:
    principal, records = principal_entities("u-1")
    workspace, workspace_record = workspace_entity("ws-1")
    tool, tool_record = tool_entity("web_search", None)
    context = {"workspace": {"__entity": workspace.to_json()}, "reads_logs": False, "writes": False, "connections": []}
    request = CedarRequest(principal, "call_tool", tool, context)
    return PointQuery("tool_admission", "call_tool", workspace.id, principal, tool.label(), PERMIT, (request,),
                      (*records, workspace_record, tool_record))


def _decide(allowed: bool = True):
    return shadow.shadow_decision("tool_admission", shadow.LegacyDecision(allowed), _query)


def test_a_published_runtime_is_the_state_the_evaluation_reads():
    runtime = PolicyRuntime(mode=MODE_ENFORCE, custom_digest="sha256:x", alias_approvals={"a": frozenset({"pii"})})
    set_policy_runtime(runtime)
    assert current_state() is runtime and current_runtime() is runtime
    assert active_mode() == MODE_ENFORCE
    reset_policy_runtime()
    assert current_state().mode == active_mode() == MODE_SHADOW


def test_the_runtime_adds_only_the_detectors_to_the_state():
    runtime, state = PolicyRuntime(), RuntimeState()
    assert runtime.key == state.key
    assert runtime.custom_detectors is runtime.draft_detectors is EMPTY_DEFINITIONS
    assert not hasattr(state, "custom_detectors")


def test_a_published_custom_policy_denies_in_enforce_mode_only():
    custom = {"custom_text": FORBID, "custom_ids": frozenset({"no-tools"}), "custom_digest": "sha256:custom"}
    set_policy_runtime(PolicyRuntime(mode=MODE_SHADOW, **custom))
    shadowed = _decide()
    assert shadowed.outcome == shadow.OUTCOME_CUSTOM and shadow.enforced_denial(True, shadowed) is None
    set_policy_runtime(PolicyRuntime(mode=MODE_ENFORCE, **custom))
    denial = shadow.enforced_denial(True, _decide())
    assert denial.policy_ids == ("no-tools",) and denial.decision_id
    assert decision_log.pending_records() == 2


def test_an_evaluation_failure_is_counted_and_never_decides(monkeypatch):
    def broken(*_args):
        raise RuntimeError("cedar down")

    monkeypatch.setattr(shadow, "evaluate", broken)
    set_policy_runtime(PolicyRuntime(mode=MODE_ENFORCE))
    comparison = _decide()
    assert comparison.outcome == shadow.OUTCOME_ERROR and shadow.enforced_denial(True, comparison) is None
    assert shadow.decision_counters()["tool_admission"][shadow.OUTCOME_ERROR] == 1
    shadow.reset_shadow_state()  # the suite-wide shadow plugin fails a test that leaves an error counted


def test_mode_off_asks_nothing():
    set_policy_runtime(PolicyRuntime(mode=MODE_OFF))
    assert _decide() is None and decision_log.pending_records() == 0


def test_a_dropped_record_is_reported_with_the_published_mode(monkeypatch):
    monkeypatch.setattr(decision_log, "_BUFFER", deque(maxlen=1))
    set_policy_runtime(PolicyRuntime(mode=MODE_ENFORCE))
    decision_log.record_decision({"id": "1"})
    decision_log.record_decision({"id": "2"})
    assert decision_log.dropped_records() == 1
    assert decision_log._dropped_marker(1)["mode"] == MODE_ENFORCE


async def test_the_request_principal_is_loaded_unless_the_engine_is_off(monkeypatch):
    async def roles(_db, _user_id):
        return ("admin",), ("ops",)

    monkeypatch.setattr(principals, "user_roles_and_groups", roles)
    set_policy_runtime(PolicyRuntime(mode=MODE_OFF))
    async with policy_principal_scope("u-1", session_id="s-1", metadata={"profile": "seat"}) as principal:
        assert principal is None
    set_policy_runtime(PolicyRuntime(mode=MODE_SHADOW))
    async with policy_principal_scope("u-1", session_id="s-1", metadata={"profile": "seat"}) as principal:
        assert current_principal() is principal
        assert principal[0] == EntityRef("AgentSession", "s-1")
        assert principal[1][0]["attrs"]["platform_admin"] is True
    assert current_principal() is None
