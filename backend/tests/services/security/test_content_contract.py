"""The content contracts: scope errors, turn classes, notices, conversations and remembered findings."""

from __future__ import annotations

import subprocess
import sys

import pytest

from app.agent.contracts.error_classification import classify_runtime_error
from app.agent.contracts.runtime_errors import RUNTIME_ERROR_CONTENT_POLICY_DENIED, ProviderRuntimeError
from app.models import Session
from app.services.content_contract.model_call_scope import (
    ModelCallScope,
    ModelCallScopeMissingError,
    model_call_scope,
    workspace_call,
)
from app.services.content_contract.notices import (
    ATTEMPT_KEY,
    TOOL_RESULT_KEY,
    attach_to_attempt,
    closed_notice,
    turn_content_obligations,
)
from app.services.content_contract.refusal import ContentPolicyRefusedError
from app.services.content_contract.turn_error import (
    TURN_ERROR_CONTENT_BLOCKED,
    recorded_turn_error_class,
    turn_error_class,
    with_turn_error_class,
)
from app.services.content_conversation import state as conversation
from app.services.content_conversation.client import METADATA_KEY, note_conversation
from app.services.content_detection.scanner import scan_text
from app.services.content_routing import conversation_state


@pytest.mark.parametrize("build", [lambda: workspace_call(" "), lambda: ModelCallScope()])
def test_a_missing_scope_is_a_content_refusal_for_the_runtime_and_the_turn(build):
    with pytest.raises(ModelCallScopeMissingError) as refused:
        build()
    assert classify_runtime_error(refused.value).error_class == RUNTIME_ERROR_CONTENT_POLICY_DENIED
    assert turn_error_class(refused.value) == TURN_ERROR_CONTENT_BLOCKED
    attempt: dict = {}
    attach_to_attempt(attempt, refused.value)
    assert attempt[ATTEMPT_KEY]["reason"] == "content_handling_scope_missing"


def test_a_scope_that_is_none_binds_nothing():
    with pytest.raises(ModelCallScopeMissingError), model_call_scope(None):  # type: ignore[arg-type]
        raise AssertionError("the body must not run")


def test_an_unscoped_call_is_a_provider_refusal_and_keeps_its_notice():
    error = ModelCallScopeMissingError("no scope", "model-a", "decision-1")
    assert isinstance(error, ContentPolicyRefusedError) and isinstance(error, ProviderRuntimeError)
    assert error.runtime_error_class == RUNTIME_ERROR_CONTENT_POLICY_DENIED
    assert (error.detail, error.policies) == ("no scope", ())
    assert error.content_notice["decision_id"] == "decision-1" and error.content_notice["model_from"] == "model-a"


def test_a_notice_accepts_every_reason_of_the_contract_and_no_other():
    for reason in ("content_policy_denied", "content_policy_unavailable", "content_route_unavailable"):
        assert closed_notice({"kind": "block", "reason": reason}, source="model")["reason"] == reason
    assert closed_notice({"kind": "block", "reason": "anything"}, source="model") is None


def test_a_turn_shows_each_notice_once_and_names_the_tool_it_came_from():
    masked = {"kind": "mask", "found": {"email": 2}, "masked": 2}
    outputs = [{"runtime_attempts": [{ATTEMPT_KEY: masked}, {ATTEMPT_KEY: masked}, {}]}, None]
    tools = [("web_fetch", {TOOL_RESULT_KEY: masked}), ("web_fetch", {TOOL_RESULT_KEY: {"kind": "mask"}})]
    notices = turn_content_obligations(outputs, tools)
    assert [(item["source"], item["tool"], item["found"]) for item in notices] == [
        ("model", None, {"email": 2}), ("tool_result", "web_fetch", {"email": 2})]


def test_a_content_refusal_is_recorded_with_the_turn_and_read_back_only_from_a_failed_one():
    refused = ContentPolicyRefusedError(("platform:x",), {"kind": "block"})
    recorded = with_turn_error_class({"error": "refused"}, refused)
    assert recorded == {"error": "refused", "error_class": "content_blocked"}
    assert recorded_turn_error_class(recorded) == TURN_ERROR_CONTENT_BLOCKED
    assert recorded_turn_error_class({"error_class": "content_blocked"}) is None
    assert recorded_turn_error_class({"error": "x", "error_class": "made_up"}) is None


def test_a_turn_error_class_comes_from_typed_attempts_never_from_the_error_text():
    failed = RuntimeError("chain failed")
    failed.runtime_attempts = [{"error_class": "timeout"}, {"error_class": "content_policy_denied"}]
    assert turn_error_class(failed) == TURN_ERROR_CONTENT_BLOCKED
    assert with_turn_error_class({"error": "x"}, RuntimeError("content_policy_denied")) == {"error": "x"}


def test_a_hook_without_a_conversation_keeps_the_one_the_session_reported():
    session = Session(id="s1", user_id="u1", metadata_={"keep": 1})
    key = note_conversation(session, {"session_id": "client-1"})
    assert key != conversation.SESSION_WIDE
    assert session.metadata_ == {"keep": 1, METADATA_KEY: key}
    assert note_conversation(session, {"session_id": 7}) == conversation.SESSION_WIDE
    assert session.metadata_[METADATA_KEY] == key


async def test_a_scan_report_reaches_the_state_as_categories_and_counts(monkeypatch):
    seen: list[tuple] = []

    async def remembered(session_id, key, **values):
        seen.append((session_id, key, values))

    monkeypatch.setattr(conversation_state, "remember_findings", remembered)
    report = scan_text("mail jane.doe@example.org", "prompt")
    await conversation_state.remember("s-1", "chat", report, route_to="governed")
    assert seen == [("s-1", "chat", {"categories": report.categories, "counts": report.counts(), "policy_id": None,
                                     "decision_id": None, "route_to": "governed"})]
    assert report.counts() == {"email": 1}


async def test_nothing_found_and_no_route_opens_no_database(monkeypatch):
    from app.db import core

    def opened():
        raise AssertionError("no session is needed")

    monkeypatch.setattr(core, "async_session_factory", opened)
    await conversation.remember_findings("s-1", "chat", categories=frozenset(), counts={})
    await conversation.remember_findings(None, "chat", categories=frozenset({"pii"}), counts={"email": 1})
    assert await conversation.load_state(None, "chat") == conversation.EMPTY_STATE


@pytest.mark.parametrize("module", [
    "app.services.content_fencing.knowledge",
    "app.services.content_contract.model_call_scope",
    "app.services.content_contract.notices",
    "app.services.content_conversation.client",
])
def test_a_leaf_loads_first_without_the_enforcement_packages(module):
    code = (f"import sys, {module}\n"
            "loaded = [name for name in sys.modules if name.startswith(('app.services.content_security', "
            "'app.services.content_routing', 'app.services.model_gateway', 'app.agent.runtime', "
            "'app.agent.providers'))]\n"
            "sys.exit(', '.join(loaded) or 0)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr
