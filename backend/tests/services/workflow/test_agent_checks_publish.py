from __future__ import annotations

import pytest

from app.models import WorkflowRun
from app.models.runtime import AgentCheck
from app.services.pr_review_bot.agent_checks import NOT_RUN
from app.services.prompt_catalog import bound_prompt_set, prompt_set_scope
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow.test_agent_checks import RULE, _model

REVIEW = {"verdict": "changes", "summary": "Rounds wrongly.", "findings": [
    {"severity": "high", "file": "totals.py", "line": 3, "fix": "Use half-away-from-zero rounding."}]}


async def _publish(db, monkeypatch, tmp_path, review_model) -> tuple[list[dict], WorkflowRun]:
    from app.services.pr_review_bot.starter import TRIGGER_WEBHOOK, start_review
    from app.services.pull_request_events import pull_request_event
    from app.services.workflow_runs.review.runner import run_due_reviews
    from tests.pr_review_bot_flow_support import HEADERS, _origin, _payload, _tools, _workspace
    from tests.workflow_run_review_support import ScriptedReviewer

    clone, head = _origin(tmp_path)
    tools = _tools(monkeypatch, clone)
    project_id, _record, _hook = await _workspace(db, trigger="both")
    db.add(AgentCheck(workspace_id=project_id, key="no-round-on-money", version=1, name="No round on money",
                      rule=RULE, scope={"paths": ["*.py"]}, severity="blocking", state="approved", enabled=True,
                      author={"kind": "person"}, edits=[]))
    await db.flush()
    monkeypatch.setattr("app.services.workflow_runs.review.call_inputs.check_model_for_run", review_model)
    started = await start_review(db, project_id, pull_request_event(_payload(head), HEADERS), trigger=TRIGGER_WEBHOOK)
    # A real installation publishes outside any agent turn: no prompt set is bound, unlike the suite's default.
    with prompt_set_scope(None):
        assert bound_prompt_set() is None
        assert await run_due_reviews(db, model_factory=ScriptedReviewer(REVIEW).factory) == 1
    statuses = [arguments["commit_status"] for tool, arguments, _kind in tools.calls
                if tool == "post_github_pull_request_review" and "commit_status" in arguments]
    run = await db.get(WorkflowRun, started.run_id)
    await db.refresh(run)
    return statuses, run


@pytest.mark.asyncio
@pytest.mark.usefixtures("scripted_pool")
async def test_the_bot_runs_its_checks_without_a_prompt_set_bound_beforehand(db, monkeypatch, tmp_path):
    model = _model(monkeypatch, {"no-round-on-money": "fail"}, place="totals.py:3")

    async def review_model(_db, _run, _factory):
        return model

    statuses, run = await _publish(db, monkeypatch, tmp_path, review_model)

    check = next(item for item in statuses if item["context"] == "octryx/check/no-round-on-money")
    assert check["state"] == "failure" and check["description"].startswith("Fails:")
    assert model.calls and "totals.py" in model.calls[0]
    assert "agent_checks_failed" not in run.context["pr_review"]


@pytest.mark.asyncio
@pytest.mark.usefixtures("scripted_pool")
async def test_checks_that_cannot_run_each_post_an_error_status(db, monkeypatch, tmp_path):
    async def broken(_db, _run, _factory):
        raise RuntimeError("synthetic outage")

    statuses, run = await _publish(db, monkeypatch, tmp_path, broken)

    check = next(item for item in statuses if item["context"] == "octryx/check/no-round-on-money")
    assert check["state"] == "error" and check["description"] == f"Not checked: {NOT_RUN}"
    assert [(item["key"], item["verdict"]) for item in run.context["pr_review"]["agent_checks"]] == [
        ("no-round-on-money", "error")]
