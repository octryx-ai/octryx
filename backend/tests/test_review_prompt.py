"""The review prompt as a pure function: an outside harness renders exactly what a run's review sends."""

from __future__ import annotations

import pytest

from app.services.workflow_runs.review.evidence import change_under_review
from app.services.workflow_runs.review.map_facts import MAP_FACTS_RULE, render_map_facts
from app.services.workflow_runs.review.prompt import ReviewRules, review_messages
from app.services.workflow_runs.review.runner import run_due_reviews
from app.services.workflow_runs.review.verdict import ANSWER_CONTRACT, ASSUMPTIONS_RULE, SCOPE_RULE
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_pause import _turn
from tests.workflow_run_review_support import CHANGES, ScriptedReviewer, _started

FENCE = "f1e2d3c4b5a69788"
DIFF = "diff --git a/x.py b/x.py\n+def x():\n+    return 1\n"
DELTA = {"schema_version": 1, "facts": [
    {"kind": "route_guard_removed", "route": "GET /admin/users", "handler": "app/admin.py#list_users",
     "guard": {"via": "router", "kind": "depends", "symbol": "app/auth.py#require_admin"}},
    {"kind": "untested_change", "symbol": "app/admin.py#list_users"}]}


def test_the_default_rules_are_a_first_round_code_review_and_map_facts_add_their_rule_only_when_present():
    system, user = review_messages(DIFF, {}, None, fence=FENCE)
    assert system.startswith("You are the independent reviewer") and SCOPE_RULE in system
    assert system.endswith(ANSWER_CONTRACT) and MAP_FACTS_RULE not in system
    assert "Confirmed tests: none\nNewest test run: none" in user and "code map facts" not in user
    assert user.endswith(f"<<<change under review {FENCE}>>>\n{DIFF}\n<<<end change under review {FENCE}>>>")
    assert review_messages(DIFF, None, "", fence=FENCE) == (system, user)

    facts = render_map_facts(DELTA, FENCE)
    with_facts = review_messages(DIFF, {}, facts, fence=FENCE)
    assert MAP_FACTS_RULE in with_facts[0] and with_facts[0].endswith(ANSWER_CONTRACT)
    assert f"{facts}\n\n<<<change under review {FENCE}>>>" in with_facts[1]
    assert review_messages(DIFF, {}, DELTA, fence=FENCE) == with_facts  # the delta itself, rendered with the fence
    assert review_messages(DIFF, {}, {"facts": []}, fence=FENCE) == (system, user)
    assert review_messages(DIFF, {}, {"facts": DELTA["facts"][1:]}, fence=FENCE) == (system, user)


def test_rule_flags_extra_rules_and_pre_rendered_test_facts():
    rules = ReviewRules(instructions="Review.", assumptions=True, extra=("Decisions rule.",))
    system, user = review_messages(DIFF, "Confirmed tests: t::a", None, rules=rules, fence=FENCE, work="ABC-1: x",
                                   tail=["after"])
    assert system.startswith("Review.\n") and ASSUMPTIONS_RULE in system
    assert system.index("Decisions rule.") < system.index(ANSWER_CONTRACT)
    assert f"<<<test facts {FENCE}>>>\nConfirmed tests: t::a\n<<<end" in user and "ABC-1: x" in user
    assert user.endswith("\n\nafter")
    failing = {"newest_run": {"all_green": False, "results": {"t::b": {"outcome": "failed"}}}}
    assert "Newest test run: not green; failing: t::b" in review_messages(DIFF, failing, None, fence=FENCE)[1]


@pytest.mark.asyncio
@pytest.mark.usefixtures("scripted_pool")
@pytest.mark.parametrize("delta", [None, DELTA])
async def test_the_real_review_sends_exactly_what_review_messages_renders(db, tmp_path, monkeypatch, delta):
    monkeypatch.setattr("app.services.workflow_runs.review.evidence.new_fence", lambda: FENCE)
    monkeypatch.setattr("app.services.code_style.brief.reviewer_checklist", lambda style: "")
    run, session = await _started(db, tmp_path)
    if delta is not None:
        run.context = {**dict(run.context or {}), "code_map_delta": delta}
        await db.commit()
    await _turn(db, session.id, ["knowledge_search"])
    reviewer = ScriptedReviewer(CHANGES)
    await run_due_reviews(db, model_factory=reviewer.factory)
    diff, _tree = await change_under_review(run, (tmp_path / "w").resolve())

    sent = reviewer.tasks[0]
    assert sent == review_messages(diff, {}, delta, fence=FENCE, work=run.title,
                                   rules=ReviewRules(instructions=reviewer.reviewer.instructions))
    assert (MAP_FACTS_RULE in sent[0], "guard depends app/auth.py#require_admin" in sent[1]) == (
        (True, True) if delta else (False, False))
