"""Parser jobs must survive races between the candidate read, a remote call and the final write."""

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.models.project.knowledge_evidence import KnowledgeProjectionOutboxEntry as Entry
from app.models.project.knowledge_evidence import KnowledgeSourceRevision
from app.models.project.knowledge_parsing import KnowledgeParseTask
from app.services.knowledge.ingestion.parser_port import TaskStatus
from app.services.knowledge.projection import outbox
from app.services.knowledge.projection.outbox_lease import LEASE_LOST
from app.services.knowledge.projection.projector import EvidenceProjector
from app.time_utils import utc_now
from tests.services.knowledge.knowledge_parsed_documents_support import FakeSandbox, _setup, _upload


async def _job(db, sandbox):
    workspace, user, runtime, _ = await _setup(db, sandbox)
    await _upload(db, runtime, workspace, user)
    return EvidenceProjector(runtime)


async def _change(db, **values):
    await db.execute(update(Entry).values(**values))
    await db.commit()


@pytest.mark.parametrize("change", ["backoff", "cursor", "retry"])
async def test_stale_candidate_cannot_overwrite_a_new_pending_generation(db, monkeypatch, change):
    await _job(db, FakeSandbox(polls=[]))
    claim = outbox._claim

    async def race(db, row, **kwargs):
        values = {"backoff": {"next_attempt_at": utc_now() + timedelta(hours=1)},
                  "cursor": {"projected_through_ordinal": 1}, "retry": {"attempt_count": 1}}
        await _change(db, **values[change])
        return await claim(db, row, **kwargs)

    monkeypatch.setattr(outbox, "_claim", race)
    assert await outbox.claim_next(db, worker_id="late") is None
    assert await db.scalar(select(Entry.state)) == "pending"


async def test_an_obsolete_worker_cannot_submit_a_parse(db):
    sandbox = FakeSandbox(polls=[])
    projector = await _job(db, sandbox)
    old = await outbox.claim_next(db, worker_id="same")
    await _change(db, claimed_until=utc_now() - timedelta(seconds=1))
    current = await outbox.claim_next(db, worker_id="same")
    assert current.entry_id == old.entry_id
    result = await projector.apply_claimed(db, old)
    assert result.outbox_state == LEASE_LOST
    assert sandbox.submitted == []


async def test_losing_the_lease_during_submit_does_not_publish_the_task(db):
    class LateSubmit(FakeSandbox):
        async def submit(self, *args, **kwargs):
            await _change(db, claimed_by="replacement")
            return await super().submit(*args, **kwargs)

    projector = await _job(db, LateSubmit(polls=[]))
    result = await projector.project_once(db, worker_id="first")
    assert result.outbox_state == LEASE_LOST and not result.deferred
    assert await db.scalar(select(KnowledgeParseTask.task_ref)) is None


@pytest.mark.parametrize("status", [TaskStatus.LOST, TaskStatus.FAILURE, TaskStatus.SUCCESS])
async def test_late_poll_cannot_remove_the_new_task_or_change_ocr(db, status):
    class LatePoll(FakeSandbox):
        async def poll(self, task_ref):
            await db.execute(update(KnowledgeParseTask).values(task_ref="replacement"))
            await _change(db, claimed_by="other")
            return status

    projector = await _job(db, LatePoll(polls=[]))
    await projector.project_once(db, worker_id="first")
    initial = await db.scalar(select(KnowledgeSourceRevision.parser_version))
    await _change(db, next_attempt_at=utc_now())
    result = await projector.project_once(db, worker_id="first")
    assert result.outbox_state == LEASE_LOST
    assert await db.scalar(select(KnowledgeParseTask.task_ref)) == "replacement"
    assert await db.scalar(select(KnowledgeSourceRevision.parser_version)) == initial


@pytest.mark.parametrize("status", [TaskStatus.FAILURE, TaskStatus.LOST])
async def test_terminal_task_error_schedules_one_new_attempt(db, status):
    sandbox = FakeSandbox(polls=[status])
    projector = await _job(db, sandbox)
    await projector.project_once(db, worker_id="parser")
    await _change(db, next_attempt_at=utc_now())
    result = await projector.project_once(db, worker_id="parser")
    assert result.failure and result.outbox_state == "pending"
    assert await db.scalar(select(KnowledgeParseTask.task_ref)) is None
    assert await db.scalar(select(Entry.attempt_count)) == 1
    assert await outbox.claim_next(db, worker_id="early") is None
    await _change(db, next_attempt_at=utc_now())
    await projector.project_once(db, worker_id="parser")
    assert await db.scalar(select(KnowledgeParseTask.task_ref)) == "task-2"


async def test_expired_parser_claims_exhaust_the_retry_budget(db):
    await _job(db, FakeSandbox(polls=[]))
    await _change(db, max_attempts=2)
    first = await outbox.claim_next(db, worker_id="first")
    assert first.attempt_count == 0
    assert await outbox.claim_next(db, worker_id="early") is None
    await _change(db, claimed_until=utc_now() - timedelta(seconds=1))
    retry = await outbox.claim_next(db, worker_id="second")
    assert retry.attempt_count == 1
    await _change(db, claimed_until=utc_now() - timedelta(seconds=1))
    assert await outbox.claim_next(db, worker_id="third") is None
    assert await db.scalar(select(Entry.state)) == "dead_letter"
    assert await db.scalar(select(Entry.attempt_count)) == 2


async def test_invalid_wait_configuration_does_not_launch_a_remote_task(db, monkeypatch):
    from app.services.knowledge.projection.parse_step import MAX_PARSE_WAIT_ENV

    monkeypatch.setenv(MAX_PARSE_WAIT_ENV, "0")
    sandbox = FakeSandbox(polls=[])
    projector = await _job(db, sandbox)
    result = await projector.project_once(db, worker_id="parser")
    assert sandbox.submitted == [] and result.failure
    assert await db.scalar(select(KnowledgeParseTask.task_ref)) is None
