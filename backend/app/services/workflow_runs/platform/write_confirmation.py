"""A person settles a write the platform cannot prove: they check the target, name the write, say what they saw."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....connector_registry import provider_modules
from ....models import User, WorkflowRun
from ....time_utils import utc_now
from ..records import WorkflowRunError, lock_run, record_event
from .external_writes import (
    DISPATCHING,
    EVENT_WRITE,
    ROUND_PREFIX,
    SCM_COMMENT_PREFIX,
    TICKET_SLOT,
    TOOL_STEP_PREFIX,
    UNRESOLVED,
    adopt,
    awaited,
    confirm,
    sent_at,
    unresolved_elsewhere,
    writes,
)
from .story_writes import STORY_SLOT, awaited_stories, story_key_taken

ACTION_APPLIED, ACTION_NOT_APPLIED = "confirm_write_applied", "confirm_write_not_applied"
# A send without a recorded end may still be running; before this nobody can say that it never arrived.
MIN_INSPECTION_AGE = timedelta(minutes=30)
MAX_EVIDENCE = 500
OpenWrite = tuple[WorkflowRun, str, dict[str, Any]]


def _in_flight(intent: dict[str, Any]) -> bool:
    return intent.get("state") == DISPATCHING and utc_now() - sent_at(intent) < MIN_INSPECTION_AGE


def _ticket_owner(slot: str):
    owners = [provider for provider in provider_modules("workflow_tickets", point="workflow.tickets").values()
              if slot.startswith(provider.WRITE_PREFIX)]
    return owners[0] if len(owners) == 1 else None


def _is_issue(slot: str) -> bool:
    provider = _ticket_owner(slot)
    return provider is not None and provider.is_issue(slot)


def _subject(run: WorkflowRun, slot: str) -> tuple[str, str] | None:
    provider = _ticket_owner(slot)
    if provider is not None:
        return provider.confirmation_subject(run, slot)
    if slot.startswith(SCM_COMMENT_PREFIX):
        return "The pull request", "comment"
    return ("The target system", "change") if slot.startswith(TOOL_STEP_PREFIX) else None


async def _open_writes(db: AsyncSession, run: WorkflowRun) -> list[OpenWrite]:
    found = [(run, slot, intent) for slot, intent in writes(run).items()
             if intent.get("state") in UNRESOLVED and _subject(run, slot)]
    waits = awaited(run)
    for run_id, slot, intent in await unresolved_elsewhere(db, run) if run.work_item_id or waits else []:
        if not run.work_item_id and waits.get(slot) != intent["ref"]:
            continue  # without a Work item, another run's write concerns this run only while its step waits for it
        if slot.startswith(STORY_SLOT):
            continue  # a split waits for the stories of every workflow: collected below
        owner = await db.get(WorkflowRun, run_id)
        # The ticket is one per Work item, whatever the workflow: it is collected below.
        if (slot != TICKET_SLOT or not run.work_item_id) and _subject(owner, slot):
            found.append((owner, slot, intent))
    if _ticket_owner(STORY_SLOT) is not None:
        found += await awaited_stories(db, run)
    if run.ticket_key or not run.work_item_id or _ticket_owner(TICKET_SLOT) is None:
        return found
    from ..succession import earlier_runs

    for earlier in await earlier_runs(db, run, same_repository=False):
        intent = writes(earlier).get(TICKET_SLOT) or {}
        if not earlier.ticket_key and intent.get("state") in UNRESOLVED:
            found.append((earlier, TICKET_SLOT, intent))
    return found


def _labels(where: str, what: str, *, found: bool) -> tuple[str, str]:
    if found:
        return (f"{where} has another run's {what}: it answers this step as well",
                f"{where} has another run's {what}: send this run's own")
    return f"{where} has the {what}", f"{where} does not have the {what}: allow it to be sent again"


async def confirmation_actions(db: AsyncSession, run: WorkflowRun) -> list[dict[str, Any]]:
    ready = [write for write in await _open_writes(db, run) if not _in_flight(write[2])]
    if not ready:
        return []
    # No step waits for the comment of a failed round: it never hides a write that one waits for.
    owner, slot, intent = min(ready, key=lambda write: write[1].startswith(ROUND_PREFIX))
    applied, not_applied = _labels(*_subject(owner, slot), found=owner.id != run.id and "found" in intent)

    def offer(key: str, label: str, ask: str) -> dict[str, Any]:
        return {"key": key, "label": label, "input": {"name": "reason", "kind": "text", "label": ask,
                                                      "default": f"{intent['ref']} ", "required": True}}

    return [
        offer(ACTION_APPLIED, applied,
              "Reference, issue key and how you checked it" if _is_issue(slot) else "Reference and how you checked it"),
        offer(ACTION_NOT_APPLIED, not_applied, "Reference and how you checked it"),
    ]


async def _require_authority(db: AsyncSession, run: WorkflowRun, owner: WorkflowRun, user: User) -> None:
    from app.services.authorization.authority import is_global_admin

    from ..access import run_access

    if user.id != run.requested_by and not await is_global_admin(db, user.id):
        raise WorkflowRunError("not_requester", "Only the run's requester or an admin confirms an external write.", 403)
    if owner.id != run.id and await run_access(db, owner, user) != "write":
        raise WorkflowRunError("run_read_only", "The write belongs to an earlier run you cannot act on; its requester "
                                                "or an admin confirms it.", 403)


async def confirm_write(db: AsyncSession, run: WorkflowRun, *, user: User, action: str, statement: str) -> None:
    await _require_authority(db, run, run, user)
    ref, _, evidence = statement.strip().partition(" ")
    evidence = evidence.strip()
    match = next((write for write in await _open_writes(db, run) if write[2]["ref"] == ref), None)
    if match is None:
        raise WorkflowRunError("unknown_external_write", "Start with the reference of the run's unconfirmed "
                                                         "write.", 422)
    owner, slot, _intent = match
    if owner.id != run.id:
        await _require_authority(db, run, owner, user)
        await lock_run(db, owner)
    intent = writes(owner).get(slot) or {}
    if intent.get("ref") != ref or intent.get("state") not in UNRESOLVED:
        raise WorkflowRunError("external_write_closed", "This write was settled meanwhile.", 409)
    if _in_flight(intent):
        raise WorkflowRunError("external_write_in_progress", "This write may still be on its way; check again later.",
                               409)
    applied = action == ACTION_APPLIED
    ticket = owner.ticket_key
    if applied and _is_issue(slot):
        ticket, _, evidence = evidence.partition(" ")
        evidence = evidence.strip()
        if not _ticket_owner(slot).ISSUE_KEY.fullmatch(ticket):
            raise WorkflowRunError("issue_key_required", "Name the issue key after the reference.", 422)
        if slot.startswith(STORY_SLOT) and await story_key_taken(db, owner, slot, ticket):
            raise WorkflowRunError("issue_key_taken", f"{ticket} is the epic or another story of this split.", 422)
    if not evidence:
        raise WorkflowRunError("evidence_required", "Say how you checked it in the target system.", 422)
    named = {"ticket_id": ticket} if applied and _ticket_owner(slot) is not None else {}
    receipt = {**named, "status": "confirmed"} if applied else None
    confirm(owner, slot, receipt=receipt)
    # A story stays with the split it belongs to: held here, it would look like a split this run had started.
    own_step = not slot.startswith(STORY_SLOT) and (slot != TICKET_SLOT or not run.work_item_id)
    if receipt and owner.id != run.id and own_step:
        adopt(run, slot, intent, receipt)
    detail = {"state": "confirmed_applied" if applied else "confirmed_not_applied", "ref": ref,
              "evidence": evidence[:MAX_EVIDENCE], **named}
    for target in {owner.id: owner, run.id: run}.values():
        record_event(db, target, EVENT_WRITE, node_id=target.current_node_id, actor_id=user.id, detail=detail)


__all__ = ["ACTION_APPLIED", "ACTION_NOT_APPLIED", "confirm_write", "confirmation_actions"]
