"""One external write of a run, sent at most once: committed before sending, looked up before any retry."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from sqlalchemy import String, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....finish_write import finish_write
from ....models import WorkflowRun
from ....time_utils import utc_now
from ..records import WorkflowRunError, lock_run, reclaim_run, record_event
from ..states import ACTIVE_STATUSES, TRIGGER_EVENTS
from ..write_compat import (
    COMMENT_PREFIX,
    FOLLOW_UP_SLOT,
    ISSUE_PREFIX,
    ROUND_PREFIX,
    TICKET_SLOT,
    link_slot,
    ticket_project,
)
from .dispatch import APPROVAL_PENDING, CLASS_TRANSIENT, FAILED, SUCCEEDED, ToolOutcome
from .open_step import current_step
from .write_evidence import accepted, content_digest, never_sent, other_content, receipt_of
from .write_hold import HELD_CODE
from .write_lock import lock_matching_writes

WRITES_KEY, WAITS_KEY = "external_writes", "external_write_waits"
DISPATCHING, UNCERTAIN, DELIVERED, NOT_SENT = "dispatching", "uncertain", "delivered", "not_sent"
UNRESOLVED = frozenset({DISPATCHING, UNCERTAIN})
UNCERTAIN_CODE = "external_write_uncertain"
EVENT_WRITE = "external_write"
SCM_COMMENT_PREFIX, TOOL_STEP_PREFIX = "scm_comment:", "tool_step:"


def with_reference(text: str, ref: str) -> str:
    return f"{text.rstrip()}\n\nReference: {ref}"


Send = Callable[[str], Awaitable[ToolOutcome]]
# The receipt of the write that carries this reference, ``{}`` when the target has none, ``None`` without an answer.
Lookup = Callable[[str], Awaitable[dict[str, Any] | None]]


def writes(run: WorkflowRun) -> dict[str, dict[str, Any]]:
    return dict(dict(run.context or {}).get(WRITES_KEY) or {})


def sent_at(intent: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(str(intent["at"]))


def awaited(run: WorkflowRun) -> dict[str, str]:
    # slot -> reference of the write of another run without a Work item that this run's step waits for.
    return dict(dict(run.context or {}).get(WAITS_KEY) or {})


def _put(run: WorkflowRun, name: str, slot: str, value: Any) -> None:
    context = dict(run.context or {})
    kept = {key: entry for key, entry in dict(context.pop(name, None) or {}).items() if key != slot}
    if value is not None:
        kept[slot] = value
    run.context = {**context, name: kept} if kept else context


def _store(run: WorkflowRun, slot: str, intent: dict[str, Any] | None) -> None:
    _put(run, WRITES_KEY, slot, intent)


def _answer(run: WorkflowRun, slot: str, intent: dict[str, Any], receipt: dict[str, Any]) -> None:
    # Outside a step the write is forgotten with the caller's own progress: a rollback keeps it. A step can still be
    # refused, fail or crash after its write, so its receipt stays until the step succeeds.
    step = current_step(run)
    _store(run, slot, {**intent, "state": DELIVERED, "receipt": receipt, "step": step} if step else None)


def forget_delivered(run: WorkflowRun, *, step: str | None = None, slots: tuple[str, ...] = ("",)) -> None:
    for slot, intent in writes(run).items():
        if intent.get("state") == DELIVERED and slot.startswith(slots) and step in (None, intent.get("step")):
            _store(run, slot, None)


def _uncertain(reason: str) -> ToolOutcome:
    return ToolOutcome(FAILED, {"code": UNCERTAIN_CODE}, reason, failure_class=CLASS_TRANSIENT)


def _moved_on() -> WorkflowRunError:
    return WorkflowRunError("run_moved_on", "The run changed while this step wrote to an external system; the "
                                            "write is looked up before it is ever sent again.", 409)


async def _claim(db: AsyncSession, run: WorkflowRun) -> None:
    if not await reclaim_run(db, run):
        raise _moved_on()


async def reconcile(db: AsyncSession, run: WorkflowRun, intent: dict[str, Any], lookup: Lookup) -> ToolOutcome:
    # Only a match settles a write: a search index lags without a bound, so "not found" proves nothing at any age.
    await db.commit()  # no row stays locked while the target is asked
    found = await lookup(str(intent["ref"]))
    await _claim(db, run)
    if found:
        record_event(db, run, EVENT_WRITE, node_id=run.current_node_id,
                     detail={"state": "reconciled", "ref": intent["ref"], **found})
        return ToolOutcome(SUCCEEDED, {**found, "status": "reconciled"})
    why = "the check for it did not complete" if found is None else "the check does not find it, which is no proof"
    return _uncertain(f"an earlier send ({intent['ref']}) may have been accepted: {why}; retry to check again, or "
                      "check the target yourself and confirm the result on the run")


def _subject(run: Any) -> tuple[Any, ...]:
    context = dict(run.context or {})
    alert = dict(context.get("alert") or {})
    return (run.requested_by, run.title, run.repository, run.ticket_key, ticket_project(context),
            context.get(TRIGGER_EVENTS), alert.get("fingerprint"), alert.get("target_id"))


async def unresolved_elsewhere(db: AsyncSession, run: WorkflowRun) -> list[tuple[str, str, dict[str, Any]]]:
    # (run id, slot, intent) of the other runs of the same work, workflow and Workspace, the newest run first.
    if run.work_item_id:
        same_work = [WorkflowRun.work_item_id == run.work_item_id]
    elif run.project_id:
        same_work = [WorkflowRun.work_item_id.is_(None), cast(WorkflowRun.context, String).contains(f'"{WRITES_KEY}"')]
    else:
        return []
    # Columns, not loaded rows: another worker may have settled a write since this session read its run.
    rows = await db.execute(select(
        WorkflowRun.id, WorkflowRun.context, WorkflowRun.requested_by, WorkflowRun.title, WorkflowRun.repository,
        WorkflowRun.ticket_key,
    ).where(
        *same_work, WorkflowRun.workflow_key == run.workflow_key, WorkflowRun.project_id == run.project_id,
        WorkflowRun.id != run.id,
    ).order_by(WorkflowRun.created_at.desc()))
    return [(row.id, slot, intent) for row in rows.all()
            for slot, intent in dict(dict(row.context or {}).get(WRITES_KEY) or {}).items()
            if intent.get("state") in UNRESOLVED
            and (run.work_item_id or not slot.startswith(ISSUE_PREFIX) or _subject(row) == _subject(run))]


async def _record_found(db: AsyncSession, run_id: str, slot: str, intent: dict[str, Any], receipt: dict[str, Any],
                        *, settled: bool) -> None:
    status = await db.scalar(select(WorkflowRun.status).where(WorkflowRun.id == run_id))
    if status in ACTIVE_STATUSES and intent["state"] == DISPATCHING:
        return  # its own worker may still be sending: a claim taken here would fail that step
    owner = await db.get(WorkflowRun, run_id)
    await lock_run(db, owner)
    current = writes(owner).get(slot) or {}
    if current.get("ref") != intent["ref"] or current.get("state") not in UNRESOLVED:
        return
    if settled:
        confirm(owner, slot, receipt=receipt)
    else:
        _store(owner, slot, {**current, "found": receipt})


def _unclear(ref: str, receipt: dict[str, Any]) -> ToolOutcome:
    where = receipt.get("ticket_id") or receipt.get("comment_id") or "found"
    return _uncertain(f"another run's send ({ref}) is at the target ({where}), but nothing proves that it is this "
                      "step's own: confirm on the run whether it answers this step")


async def _settle_elsewhere(db: AsyncSession, run: WorkflowRun, slot: str, lookup: Lookup, digest: str | None,
                            others: list[tuple[str, dict[str, Any]]]) -> ToolOutcome | None:
    # One an earlier run knew to be delivered never stands in for this step's write. One found now does when it says
    # the same; without a Work item an unknown content is left to a person.
    blocked: ToolOutcome | None = None
    _put(run, WAITS_KEY, slot, None)
    for run_id, intent in others:
        known = await reconcile(db, run, intent, lookup)
        other = other_content(intent, digest)
        if known.ok:
            own = not other and bool(run.work_item_id or (digest and intent.get("content") == digest))
            await _record_found(db, run_id, slot, intent, receipt_of(known), settled=own or other)
            if other:
                continue
            if own:
                _put(run, WAITS_KEY, slot, None)
                _answer(run, slot, intent, receipt_of(known))
                return known
            known = _unclear(str(intent["ref"]), receipt_of(known))
        if blocked is None and not run.work_item_id:
            _put(run, WAITS_KEY, slot, intent["ref"])
        blocked = blocked or known
    return blocked


async def _reserve(db: AsyncSession, run: WorkflowRun, slot: str, intent: dict[str, Any],
                   answered: set[str]) -> list[tuple[str, dict[str, Any]]]:
    # Commits the intent unless another run has an open write that is not ``answered`` yet: those are returned, to be
    # looked up without the lock. The check and the intent share one lock, so of two first sends one sees the other.
    await _claim(db, run)
    await lock_matching_writes(db, run, slot)
    others = [(run_id, other) for run_id, open_slot, other in await unresolved_elsewhere(db, run)
              if open_slot == slot and other["ref"] not in answered]
    if not others:
        _put(run, WAITS_KEY, slot, None)
        _store(run, slot, intent)
    await db.commit()
    return others


async def _require_claim_before_send(db: AsyncSession, run: WorkflowRun, slot: str, intent: dict[str, Any]) -> None:
    # The commit released the claim: a run that changed since (aborted, handed over) must not send any more.
    current = await db.scalar(select(WorkflowRun.state_version).where(WorkflowRun.id == run.id))
    if current == run.state_version:
        return
    await db.refresh(run)
    await lock_run(db, run)
    if writes(run).get(slot) == intent:
        _store(run, slot, {**intent, "state": NOT_SENT})  # known: nothing left the platform
        await db.commit()
    raise _moved_on()


async def send_once(db: AsyncSession, run: WorkflowRun, *, slot: str, send: Send, lookup: Lookup,
                    receipt_key: str | None = None, content: str | None = None) -> ToolOutcome:
    # ``slot`` names what is written; its reference travels with the write, so the target can be asked for it. With
    # ``content``, a proven write of another text does not answer this one.
    digest = content_digest(content)
    await _claim(db, run)  # before the intent is read: a stale worker must not act on an old one
    intent = writes(run).get(slot) or {}
    if intent.get("state") == DELIVERED and not other_content(intent, digest):
        receipt = dict(intent.get("receipt") or {})
        _answer(run, slot, intent, receipt)
        return ToolOutcome(SUCCEEDED, receipt)
    if intent.get("state") in UNRESOLVED:
        known = await reconcile(db, run, intent, lookup)
        if known.ok and not other_content(intent, digest):
            _answer(run, slot, intent, receipt_of(known))
        if not known.ok or not other_content(intent, digest):
            return known
    kept = intent.get("ref") if intent.get("state") == NOT_SENT else None  # a proven write keeps its reference
    ref = str(kept or f"octryx{uuid.uuid4().hex[:16]}")
    dispatching = {"state": DISPATCHING, "ref": ref, "at": utc_now().isoformat(),
                   **({"content": digest} if digest else {})}
    answered: set[str] = set()
    while others := await _reserve(db, run, slot, dispatching, answered):
        if (known := await _settle_elsewhere(db, run, slot, lookup, digest, others)) is not None:
            return known
        answered.update(str(other["ref"]) for _run_id, other in others)  # proven to say something else
    await _require_claim_before_send(db, run, slot, dispatching)
    outcome = await send(ref)
    # The target may have answered: a cancellation must not lose that evidence.
    return await finish_write(_settle(db, run, slot, outcome, receipt_key))


def confirm(run: WorkflowRun, slot: str, *, receipt: dict[str, Any] | None) -> None:
    # A person's checked answer: the receipt of the write, or ``None`` when the target never took it. A resend keeps
    # the reference, so a late arrival is still found.
    intent = writes(run)[slot]
    receipt = intent.get("found") if receipt is None else receipt  # another run saw it there: never sent again
    settled = {"state": NOT_SENT} if receipt is None else {"state": DELIVERED, "receipt": receipt}
    _store(run, slot, {**intent, **settled})


def adopt(run: WorkflowRun, slot: str, intent: dict[str, Any], receipt: dict[str, Any]) -> None:
    # The step of this run waited for that write of another run: its receipt answers the step here as well.
    if (writes(run).get(slot) or {}).get("state") not in UNRESOLVED:
        _store(run, slot, {**intent, "state": DELIVERED, "receipt": receipt})


async def _settle(db: AsyncSession, run: WorkflowRun, slot: str, outcome: ToolOutcome,
                  receipt_key: str | None) -> ToolOutcome:
    await _claim(db, run)
    intent = writes(run)[slot]
    if outcome.state == APPROVAL_PENDING or outcome.result.get("code") == HELD_CODE:
        _store(run, slot, {**intent, "state": NOT_SENT})  # the approved call must carry the same reference
        return outcome
    if accepted(outcome, receipt_key):
        _store(run, slot, {**intent, "state": DELIVERED, "receipt": receipt_of(outcome)})
        await db.commit()
        await _claim(db, run)
        _answer(run, slot, intent, receipt_of(outcome))
        return outcome
    if never_sent(outcome):
        _store(run, slot, None)
        return outcome
    _store(run, slot, {**intent, "state": UNCERTAIN})
    record_event(db, run, EVENT_WRITE, node_id=run.current_node_id,
                 detail={"state": UNCERTAIN, "ref": intent["ref"], "reason": outcome.reason or None})
    await db.commit()
    await _claim(db, run)
    return _uncertain(f"the write may have been accepted ({outcome.reason or 'no receipt'}); a retry looks it up "
                      "before anything is sent again"[:500])


__all__ = ["COMMENT_PREFIX", "FOLLOW_UP_SLOT", "ROUND_PREFIX", "TICKET_SLOT", "link_slot",
           "DISPATCHING", "EVENT_WRITE", "SCM_COMMENT_PREFIX", "TOOL_STEP_PREFIX", "UNCERTAIN_CODE", "UNRESOLVED",
           "WRITES_KEY", "adopt", "awaited", "confirm", "forget_delivered", "reconcile", "send_once", "sent_at",
           "unresolved_elsewhere", "writes"]
