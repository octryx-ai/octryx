"""A pull request comment of a run is sent once: whatever happens after the send, it is looked up, never repeated."""

from __future__ import annotations

import asyncio

import pytest

from app.models import WorkflowRun
from app.services.workflow_runs.platform import external_writes, scm_comment
from app.services.workflow_runs.platform.dispatch import read_outcome
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_platform_actions import _definition, _item, _run

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
COMMENT = {"text_from": "work_item"}
LOST = {"error": "Tool execution failed: ReadTimeout", "tool_execution": {"reason": "tool_exception"}}
REPOSITORY = "bitbucket:acme/payments"
BRANCH = "feature/PAY-1"
SLOT = "scm_comment:bitbucket:acme/payments:act:7"


def _head(number: int, *, repository: str = "acme/payments", branch: str = BRANCH) -> dict:
    return {"number": number, "source_branch": branch, "head_repository": repository}


class FakeBitbucket:
    def __init__(self, monkeypatch):
        self.heads = [_head(7)]
        self.comments: list[tuple[str, str]] = []
        self.reads: list[dict] = []
        self.fail: str | None = None
        self.read_answer: dict | None = None
        monkeypatch.setattr(scm_comment, "dispatch_tool", self.dispatch)

    async def dispatch(self, db, run, tool, arguments, *, capability_class):
        assert (arguments["project_key"], arguments["repo_slug"]) == ("acme", "payments")
        if tool == "list_bitbucket_pull_request_heads":
            assert capability_class == "read_only"
            self.reads.append(arguments)
            return read_outcome(self.read_answer or self._read(arguments))
        assert (tool, capability_class) == ("add_bitbucket_pull_request_comment", "deliver")
        fail, self.fail = self.fail, None
        if fail == "rejected":
            return read_outcome({"error": "bad request", "status_code": 400})
        if fail == "pending":
            return read_outcome({"approval_required": True, "approval_id": "a1", "approval_status": "pending"})
        if fail == "not_arrived":
            return read_outcome(LOST)
        self.comments.append((str(arguments.get("pr_id")), arguments["text"]))
        if fail == "crash":
            raise asyncio.CancelledError
        if fail == "no_receipt":
            return read_outcome({"status": "created"})
        return read_outcome(LOST if fail == "lost" else {"status": "created", "comment_id": len(self.comments)})

    def _read(self, arguments):
        if pr := arguments.get("comments_pr_id"):
            return {"comments": [{"id": str(at), "pr": number, "body": text}
                                 for at, (number, text) in enumerate(self.comments, 1) if number == pr]}
        return {"pull_requests": self.heads}

    def lookups(self) -> list[str]:
        return [read["comments_pr_id"] for read in self.reads if "comments_pr_id" in read]


@pytest.fixture
def fake(monkeypatch):
    return FakeBitbucket(monkeypatch)


async def _ready(db, item=None) -> WorkflowRun:
    item = item or await _item(db)
    run = await _run(db, _definition("jira.transition", {"work_state": "review"}), work_item_id=item.id)
    run.repository, run.branch, run.current_node_id, run.pull_request = REPOSITORY, BRANCH, "act", None
    await db.commit()
    return run


async def _rerun(db, run: WorkflowRun) -> WorkflowRun:
    from app.models.runtime.secure_work import WorkItem

    run.status = "aborted"
    await db.commit()
    later = await _ready(db, await db.get(WorkItem, run.work_item_id))
    later.workflow_key = run.workflow_key
    await db.commit()
    return later


def _states(run) -> dict[str, str]:
    return {slot: intent["state"] for slot, intent in external_writes.writes(run).items()}


async def test_a_delivered_comment_is_pinned_and_carries_its_reference(db, fake):
    run = await _ready(db)
    sent = await scm_comment.comment(db, run, COMMENT)
    assert (sent.ok, sent.result["comment_id"]) == (True, 1)
    [(number, text)] = fake.comments
    assert number == "7" and "\n\nReference: octryx" in text
    assert external_writes.writes(run) == {} and fake.lookups() == []


@pytest.mark.parametrize("fail", ["lost", "no_receipt"])
async def test_a_comment_without_a_receipt_is_found_and_never_repeated(db, fake, fail):
    run = await _ready(db)
    fake.fail = fail
    first = await scm_comment.comment(db, run, COMMENT)
    assert (first.ok, first.result["code"]) == (False, external_writes.UNCERTAIN_CODE)
    assert _states(run) == {SLOT: "uncertain"}
    again = await scm_comment.comment(db, run, COMMENT)
    assert (again.ok, again.result["status"], again.result["comment_id"]) == (True, "reconciled", "1")
    assert len(fake.comments) == 1 and external_writes.writes(run) == {}


async def test_a_crash_after_the_send_leaves_a_committed_intent(db, fake):
    run = await _ready(db)
    fake.fail = "crash"
    with pytest.raises(asyncio.CancelledError):
        await scm_comment.comment(db, run, COMMENT)
    await db.rollback()
    await db.refresh(run)
    assert _states(run) == {SLOT: "dispatching"}
    assert (await scm_comment.comment(db, run, COMMENT)).ok and len(fake.comments) == 1


async def test_a_receipt_survives_the_rollback_of_the_step(db, fake):
    run = await _ready(db)
    assert (await scm_comment.comment(db, run, COMMENT)).ok
    await db.rollback()
    await db.refresh(run)
    assert (await scm_comment.comment(db, run, COMMENT)).ok
    assert len(fake.comments) == 1 and fake.lookups() == []


async def test_the_lookup_stays_on_the_pinned_pull_request(db, fake):
    run = await _ready(db)
    fake.fail = "lost"
    await scm_comment.comment(db, run, COMMENT)
    fake.heads = [_head(9)]
    run.pull_request = {"id": 9}
    await db.commit()
    assert (await scm_comment.comment(db, run, COMMENT)).ok
    assert fake.lookups() == ["7"] and len(fake.comments) == 1


@pytest.mark.parametrize("answer", [None, {"error": "Bitbucket is down"}, {"status": "ok"}])
async def test_an_inconclusive_lookup_stops_for_a_person(db, fake, answer):
    run = await _ready(db)
    fake.fail = "not_arrived"
    await scm_comment.comment(db, run, COMMENT)
    fake.read_answer = answer
    for _ in range(2):
        stopped = await scm_comment.comment(db, run, COMMENT)
        assert stopped.result["code"] == external_writes.UNCERTAIN_CODE and "confirm" in stopped.reason
    assert fake.comments == [] and _states(run) == {SLOT: "uncertain"}


async def test_a_refusal_of_the_target_may_be_retried(db, fake):
    run = await _ready(db)
    fake.fail = "rejected"
    assert not (await scm_comment.comment(db, run, COMMENT)).ok and external_writes.writes(run) == {}
    assert (await scm_comment.comment(db, run, COMMENT)).ok and len(fake.comments) == 1


async def test_an_approved_comment_keeps_its_reference_and_pull_request(db, fake):
    run = await _ready(db)
    fake.fail = "pending"
    assert (await scm_comment.comment(db, run, COMMENT)).state == "approval_pending"
    reference = external_writes.writes(run)[SLOT]["ref"]
    fake.heads = []
    assert (await scm_comment.comment(db, run, COMMENT)).ok
    assert fake.comments[0][0] == "7" and reference in fake.comments[0][1]


async def test_a_new_run_settles_the_unresolved_comment_of_an_earlier_one(db, fake):
    earlier = await _ready(db)
    fake.fail = "lost"
    await scm_comment.comment(db, earlier, COMMENT)
    run = await _rerun(db, earlier)
    known = await scm_comment.comment(db, run, COMMENT)
    assert (known.ok, known.result["status"], len(fake.comments)) == (True, "reconciled", 1)
    assert _states(earlier) == {SLOT: "delivered"} and external_writes.writes(run) == {}


async def test_a_new_run_stops_while_an_earlier_comment_is_unproven(db, fake):
    earlier = await _ready(db)
    fake.fail = "not_arrived"
    await scm_comment.comment(db, earlier, COMMENT)
    run = await _rerun(db, earlier)
    stopped = await scm_comment.comment(db, run, COMMENT)
    assert stopped.result["code"] == external_writes.UNCERTAIN_CODE and fake.comments == []
    external_writes.confirm(earlier, SLOT, receipt=None)
    await db.commit()
    assert (await scm_comment.comment(db, run, COMMENT)).ok and len(fake.comments) == 1


@pytest.mark.parametrize(("heads", "reason"), [
    ([], "no open pull request"),
    ([_head(7, repository="fork/payments"), _head(8, branch="other")], "no open pull request"),
    ([_head(7), _head(8)], "#7, #8"),
])
async def test_an_unclear_pull_request_is_never_guessed(db, fake, heads, reason):
    run = await _ready(db)
    fake.heads = heads
    refused = await scm_comment.comment(db, run, COMMENT)
    assert not refused.ok and reason in refused.reason
    assert fake.comments == [] and external_writes.writes(run) == {}
