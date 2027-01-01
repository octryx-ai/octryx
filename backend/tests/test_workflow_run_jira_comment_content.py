"""A Jira comment found after a lost reply answers a step only when it says what the step says now."""

from __future__ import annotations

import pytest

from app.models.runtime.secure_work import WorkItem
from app.services.workflow_runs.engine import published_phased_flow, start_phased_run
from app.services.workflow_runs.platform import jira
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_jira_write_recovery import COMMENT, FakeJira, _ready

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]


@pytest.fixture
def fake(monkeypatch):
    return FakeJira(monkeypatch)


@pytest.mark.parametrize("later_run", [False, True])
@pytest.mark.parametrize("edge", [None, "retry"])
@pytest.mark.parametrize(("second", "comments"), [("first wording", 1), ("second wording", 2)])
async def test_a_found_comment_answers_only_the_same_text(db, fake, monkeypatch, second, comments, edge, later_run):
    run = await _ready(db)
    texts = iter(["first wording", second])

    async def run_text(*_args):
        return next(texts)

    monkeypatch.setattr(jira, "run_text", run_text)
    fake.fail = "lost"
    assert not (await jira.comment(db, run, COMMENT, round_edge=edge)).ok
    if later_run:
        flow, version = await published_phased_flow(db, run.workflow_key, run.project_id)
        node, item = run.current_node_id, await db.get(WorkItem, run.work_item_id)
        run = await start_phased_run(db, user=await admin_user(db), flow=flow, version=version, item=item,
                                     project_id=run.project_id, repository=None, branch=None, session=None)
        run.current_node_id = node
    assert (await jira.comment(db, run, COMMENT, round_edge=edge)).ok
    assert len(fake.comments) == comments and second in fake.comments[-1]
