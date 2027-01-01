"""Propose lessons from this session: on a person's request one governed model call reads what the session kept; its
drafts join the convention queue as ``session_lesson`` corrections and wait for four eyes like any other convention."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, CheckProposal, Message, Session, ToolCall
from ...time_utils import utc_now
from ..check_proposal_store.rules import STATE_PROPOSED, CheckProposalRefusedError
from ..redaction_policy import redact_secret_text
from ..session_contracts.tool_call_status import TOOL_CALL_STATUS_DENIED

SOURCE = "session_lesson"
AUDIT_ACTION = "check_proposal.session_lessons_requested"
MAX_LESSONS = 3
MAX_LESSON_CHARS = 300
MAX_REQUESTS_PER_SESSION_DAY = 3
MAX_EVIDENCE_CHARS = 16_000
MAX_SUMMARY_CHARS = 3_000
MAX_REFUSALS = 20
MAX_MESSAGES_CHARS = 6_000
MAX_MESSAGES = 60
MAX_MESSAGE_CHARS = 1_200
ANSWER_CONTRACT = 'Answer only with JSON: {"lessons": [{"text": "..."}]}.'


def _clean(text: Any, limit: int) -> str:
    return redact_secret_text(" ".join(str(text or "").split()), max_chars=limit)


def _entry_text(entry: Any) -> str:
    message = entry.get("message") if isinstance(entry, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    parts = [block.get("text") for block in content or [] if isinstance(block, dict) and block.get("type") == "text"]
    return " ".join(part for part in parts if isinstance(part, str))


def _newest_within(lines: list[str], budget: int) -> list[str]:
    kept: list[str] = []
    for line in lines:  # newest first
        if len(line) + 1 > budget:
            break
        kept.append(line)
        budget -= len(line) + 1
    return kept[::-1]


async def _transcript_tail(db: AsyncSession, session_id: str, budget: int) -> list[str]:
    from ...models import SessionTranscriptChunk
    from ...stored_masking import redact_entry
    from ..session_transcripts.store import STREAM_MAIN, read_chunk_lines

    chunks = (await db.execute(select(SessionTranscriptChunk).where(
        SessionTranscriptChunk.session_id == session_id, SessionTranscriptChunk.stream == STREAM_MAIN,
    ).order_by(SessionTranscriptChunk.first_line.desc()))).scalars().all()
    newest: list[str] = []
    used = 0
    for chunk in chunks:
        for entry in reversed(await read_chunk_lines(chunk)):
            role = entry.get("type") if isinstance(entry, dict) else None
            text = _entry_text(redact_entry(entry)) if role in ("user", "assistant") else ""
            if text.strip():
                newest.append(f"{role}: {_clean(text, MAX_MESSAGE_CHARS)}")
                used += len(newest[-1]) + 1
        if used >= budget:
            break
    return _newest_within(newest, budget)


async def session_evidence(db: AsyncSession, session: Session) -> str:
    # Each part has its own budget, so a long transcript never pushes out the summary, the refusals or the newest
    # messages; only the transcript is cut, and it keeps its end.
    head: list[str] = []
    summary = dict(session.metadata_ or {}).get("summary")
    if isinstance(summary, str) and summary.strip():
        head.append(f"Summary: {_clean(summary, MAX_SUMMARY_CHARS)}")
    refused = (await db.execute(select(ToolCall).where(
        ToolCall.session_id == session.id, ToolCall.status == TOOL_CALL_STATUS_DENIED).order_by(
        ToolCall.created_at.desc()).limit(MAX_REFUSALS))).scalars().all()
    head.extend(f"Refused tool call: {row.tool_name} ({dict(row.parameters or {}).get('reason') or 'refused'})"
                for row in reversed(refused))
    rows = (await db.execute(select(Message).where(Message.session_id == session.id).order_by(
        Message.created_at.desc()).limit(MAX_MESSAGES))).scalars().all()
    messages = _newest_within([f"{row.role}: {_clean(row.content, MAX_MESSAGE_CHARS)}" for row in rows
                               if row.role in ("user", "assistant") and str(row.content or "").strip()],
                              MAX_MESSAGES_CHARS)
    used = sum(len(line) + 1 for line in head + messages)
    transcript = await _transcript_tail(db, session.id, max(MAX_EVIDENCE_CHARS - used, 0))
    return "\n".join([*head, *messages, *transcript])


def lessons_of(reply: Any) -> list[str]:
    found = reply.get("lessons") if isinstance(reply, dict) else None
    texts: list[str] = []
    for item in found if isinstance(found, list) else []:
        text = " ".join(str(item.get("text") or "").split()) if isinstance(item, dict) else ""
        # A draft that carried a secret is dropped whole, never kept redacted.
        if text and len(text) <= MAX_LESSON_CHARS and redact_secret_text(text) == text:
            texts.append(text)
    return texts[:MAX_LESSONS]


async def _requests_today(db: AsyncSession, session_id: str) -> int:
    since = (utc_now() - timedelta(days=1)).replace(tzinfo=None)
    return int(await db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == AUDIT_ACTION, AuditLog.resource_id == session_id, AuditLog.created_at >= since)) or 0)


def _unavailable(state: str) -> CheckProposalRefusedError:
    if state == "unavailable":
        return CheckProposalRefusedError(state, "The review model did not answer; instead try again in a moment.", 409)
    return CheckProposalRefusedError(state, "No review model may answer for this Workspace; instead ask an admin to "
                                     "configure one.", 409)


async def _outcome(db: AsyncSession, workspace_id: str, rows: list[tuple[Any, str]], since: str) -> dict[str, Any]:
    proposed: list[str] = []
    known: list[dict[str, str]] = []
    for row, ref in rows:
        proposal = (await db.execute(select(CheckProposal).where(
            CheckProposal.workspace_id == workspace_id, CheckProposal.signature_id == row.id).order_by(
            CheckProposal.created_at.desc()).limit(1))).scalar_one_or_none()
        if proposal is None:
            continue
        # Only a proposal this call made or added to counts as proposed; a lesson seen before says how it stands.
        added = any(item.get("ref") == ref and str(item.get("at") or "") >= since for item in row.occurrences or [])
        if proposal.state == STATE_PROPOSED and added:
            proposed.append(proposal.id)
        else:
            known.append({"id": proposal.id, "state": proposal.state})
    state = "proposed" if proposed else "already_known" if known else "nothing_to_propose"
    return {"state": state, "proposal_ids": proposed, "already_known": known}


async def propose_from_session(db: AsyncSession, *, workspace_id: str, session_id: str, user_id: str,
                               model_factory: Any = None) -> dict[str, Any]:
    from ...models import Project
    from ..knowledge.memory.capture_model import CaptureModelUnavailableError, governed_capture_model
    from ..prompt_catalog import render_prompt
    from ..prompt_catalog.out_of_turn import scoped_prompt_set
    from ..workflow_runs.corrections.store import SESSION_LINK, WORKSPACE_WIDE, Correction, capture, settings

    session = await db.get(Session, session_id)
    if session is None or session.project_id != workspace_id or session.user_id != user_id:
        raise CheckProposalRefusedError("session_not_found", "No such session of yours in this Workspace.", 404)
    if SOURCE not in settings(await db.get(Project, workspace_id))["sources"]["value"]:
        raise CheckProposalRefusedError("needs_configuration", "This Workspace keeps no lessons from sessions; "
                                        "instead add session_lesson to its correction sources.", 409)
    if await _requests_today(db, session_id) >= MAX_REQUESTS_PER_SESSION_DAY:
        raise CheckProposalRefusedError("limited", "This session's lessons were asked for three times today; instead "
                                        "review the proposals already made.", 429)
    evidence = await session_evidence(db, session)
    if not evidence.strip():
        return {"state": "nothing_to_propose", "proposal_ids": [], "already_known": []}
    db.add(AuditLog(user_id=user_id, session_id=session_id, action=AUDIT_ACTION, resource_type="session",
                    resource_id=session_id, project_id=workspace_id, details={"evidence_chars": len(evidence)}))
    async with scoped_prompt_set(db, workspace_id=workspace_id):
        system = render_prompt("coding.lessons.session_system", answer_contract=ANSWER_CONTRACT)
        message = render_prompt("coding.lessons.session_evidence", evidence=evidence)
    try:
        model = await (model_factory or governed_capture_model)(db, project_id=workspace_id, user_id=user_id,
                                                                session_id=session_id)
        reply = await model.json(system=system, user=message)
    except CaptureModelUnavailableError as error:
        await db.commit()
        raise _unavailable(str(error.state)) from None
    except (ValueError, json.JSONDecodeError):
        reply = {}
    since = utc_now().isoformat()
    rows = []
    for text in lessons_of(reply):
        ref = f"lesson/{session_id}/{hashlib.sha256(text.encode()).hexdigest()[:16]}"
        row = await capture(db, workspace_id, WORKSPACE_WIDE, ".", Correction(
            SOURCE, SOURCE, text, link=SESSION_LINK.format(session_id=session_id), ref=ref, by=(user_id,),
            exact=True))
        if row is not None:
            rows.append((row, ref))
    found = await _outcome(db, workspace_id, rows, since)
    await db.commit()
    return found


__all__ = ["AUDIT_ACTION", "SOURCE", "lessons_of", "propose_from_session", "session_evidence"]
