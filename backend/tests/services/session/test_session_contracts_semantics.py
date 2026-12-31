"""What the pure session contracts decide: titles, run state, refusals, children, thinking levels, object keys."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime
from decimal import Decimal

import pytest

from app.models import Session, User
from app.services.session_contracts.child_limits import (
    CHILD_TASK_KEY,
    ORIGIN_CHILD,
    READ_ONLY_MODE,
    STATE_CANCELLED,
    budget_bounds,
    max_parallel,
    max_total,
)
from app.services.session_contracts.child_tasks import child_resume_mode, child_task, children_of, set_task, task_state
from app.services.session_contracts.metadata import get_session_metadata, set_session_metadata_value
from app.services.session_contracts.run_state import get_session_run_completion_reason, get_session_run_status
from app.services.session_contracts.thinking_levels import resolve_thinking_level
from app.services.session_contracts.titles import apply_prompt_title, apply_run_title, apply_user_title
from app.services.session_contracts.turn_refusals import REFUSAL_HTTP_STATUS, TurnRefusalState, TurnRefusedError
from app.services.session_contracts.turn_request import TurnRequest
from app.services.session_contracts.workspace_objects import (
    SessionWorkspaceStorageConfig,
    normalize_workspace_storage_backend,
    normalize_workspace_storage_prefix,
    workspace_current_object_key,
)


def _session(**values) -> Session:
    return Session(id="s1", user_id="u1", **values)


def test_a_run_title_replaces_the_prompt_title_but_never_the_users():
    metadata: dict = {}
    apply_prompt_title(metadata, "please draft the incident timeline")
    apply_run_title(metadata, "  OE-12   Fix login ")
    assert metadata == {"title": "OE-12 Fix login", "title_source": "run"}

    assert apply_user_title(metadata, "Mine")
    apply_run_title(metadata, "OE-13 Other")
    assert metadata == {"title": "Mine", "title_source": "user"}


def test_metadata_writes_replace_the_mapping_and_an_empty_value_removes_the_key():
    before = {"run_status": " Completed ", "keep": 1}
    session = _session(metadata_=before)
    assert get_session_run_status(session) == "completed"
    assert get_session_run_completion_reason(session) == ""

    set_session_metadata_value(session, "run_status", "")
    assert get_session_metadata(session) == {"keep": 1}
    assert before == {"run_status": " Completed ", "keep": 1}


def test_every_refusal_state_has_one_client_or_server_error_status():
    assert set(REFUSAL_HTTP_STATUS) == set(TurnRefusalState)
    refused = TurnRefusedError(TurnRefusalState.SESSION_ARCHIVED, "archived")
    assert (refused.refusal.http_status, str(refused)) == (409, "session_archived")


def test_a_turn_request_defaults_to_the_platform_agent_mode():
    from app.services.agent_mode import DEFAULT_AGENT_MODE_KEY

    request = TurnRequest(user_id="u1", prompt="hi")
    assert (request.agent_type, request.session_scope) == (DEFAULT_AGENT_MODE_KEY, "own_or_new")
    with pytest.raises(FrozenInstanceError):
        request.prompt = "changed"


def test_child_limits_have_defaults_but_an_invalid_policy_never_falls_back_to_them():
    assert (max_parallel(None), max_total({}), budget_bounds({})) == (3, 24, (None, None))
    assert max_parallel({"children": {"max_parallel": 10}}) == 10
    for invalid in (0, 11, True, "3"):
        assert max_parallel({"children": {"max_parallel": invalid}}) is None
    for invalid in (0, True, "24"):
        assert max_total({"children": {"max_total": invalid}}) is None
    broken = {"children": []}
    assert (max_parallel(broken), max_total(broken), budget_bounds(broken)) == (None, None, None)


def test_child_budgets_are_exact_positive_amounts():
    policy = {"children": {"default_budget_usd": 0.1, "max_budget_usd": "2.50"}}
    assert budget_bounds(policy) == (Decimal("0.1"), Decimal("2.50"))
    assert budget_bounds({"children": {"max_budget_usd": 1}}) == (None, Decimal("1"))
    for invalid in (0, -1, "NaN", "Infinity", "free", True):
        assert budget_bounds({"children": {"max_budget_usd": invalid}}) is None


def test_only_a_child_session_carries_a_child_task():
    task = {"state": "running", "read_only": True}
    assert child_task(None) is None
    assert child_task(_session(origin="chat", metadata_={CHILD_TASK_KEY: task})) is None

    child = _session(origin=ORIGIN_CHILD, metadata_={CHILD_TASK_KEY: task, "title": "T"})
    assert (task_state(child), child_resume_mode(child)) == ("running", READ_ONLY_MODE)
    set_task(child, state=STATE_CANCELLED)
    assert child_resume_mode(child) is None
    assert child.metadata_["title"] == "T"
    assert task["state"] == "running"


@pytest.mark.parametrize(("asked", "level"), [(" deep ", "deep"), ("off", "off"), ("", "light"), ("max", "light")])
def test_an_unknown_thinking_level_is_light(asked, level):
    assert resolve_thinking_level(asked) == level


def test_object_keys_stay_below_the_session_prefix():
    config = SessionWorkspaceStorageConfig(backend="s3", bucket="b", prefix=normalize_workspace_storage_prefix("a\\b/"))
    assert workspace_current_object_key(config, session_id="s/../1", relative_path="src\\x.py") == (
        "a/b/sessions/s-..-1/workspace/current/src/x.py")
    for escape in ("../x", "/etc/passwd", ""):
        with pytest.raises(ValueError):
            workspace_current_object_key(config, session_id="s1", relative_path=escape)
    assert normalize_workspace_storage_backend("ftp") == "disabled"


@pytest.mark.asyncio
async def test_children_are_listed_by_start_then_task_order(db):
    db.add(User(id="lead", username="lead", email="lead@example.com", password_hash="synthetic"))
    await db.flush()
    db.add(Session(id="parent", user_id="lead", metadata_={}))
    await db.flush()

    started = datetime(2026, 1, 1)
    for key, origin, metadata in (
        ("second", ORIGIN_CHILD, {CHILD_TASK_KEY: {"index": 1}}),
        ("first", ORIGIN_CHILD, {CHILD_TASK_KEY: {"index": 0}}),
        ("untasked", ORIGIN_CHILD, {}),
        ("branch", "chat", {CHILD_TASK_KEY: {"index": 0}}),
    ):
        db.add(Session(id=key, user_id="lead", parent_session_id="parent", origin=origin, metadata_=metadata,
                       started_at=started))
    await db.flush()

    assert [child.id for child in await children_of(db, "parent")] == ["first", "second"]
