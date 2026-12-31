"""Knowledge that needs a reviewer: conflicting decisions, changed or expired evidence and reported gaps.
Only a person who may review the Workspace's knowledge gets signals, and only from sources they can read now."""

from __future__ import annotations

import asyncio
import hashlib
import json
from itertools import groupby
from typing import Any
from urllib.parse import urlencode

from octryx_knowledge.consolidation import current_day
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ..knowledge.access.authorization import (
    AuthorizedWorkspace,
    WorkspaceWriteForbiddenError,
    authorize_workspace,
)
from ..knowledge.ledger.citations import ResolvedCitation, resolve_citations
from ..knowledge.ledger.current_reads import Revision, Span, current_revisions, readable_spans
from ..knowledge.ledger.errors import WorkspaceNotAccessibleError
from ..knowledge.memory.feedback_query import list_feedback, parse_feedback_filter
from ..knowledge.memory.verification import list_cases
from ..knowledge.memory.visibility import RECALLABLE_STATES
from ..knowledge.temporal.decision_evidence import decision_context
from ..knowledge.text_safety import remove_unsafe_chars
from ..redaction_policy import redact_secret_text
from .signal_coverage import incomplete

MAX_PER_KIND = 20
MAX_CASE_PAGES = 4
MAX_REVISIONS = 20
MAX_SPANS_PER_REVISION = 20
MAX_FEEDBACK = 100
MAX_EVIDENCE = 6
_MAX_TITLE_CHARS = 120
_KINDS = ("decision_conflict", "evidence_changed", "evidence_expired", "knowledge_gap")
_GAP_ASPECTS = {"sources": "sources", "completeness": "completeness"}
_CONFLICT_REASONS = {
    "inconsistent_dates": "its validity dates contradict each other",
    "effective_and_recorded_order_differ": "the recorded and effective dates give a different order",
    "report_and_withdrawal_on_same_day": "a report and a withdrawal carry the same date",
}

Signal = dict[str, Any]


def _version(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:32]


def _href(workspace_id: str, tab: str, **params: str) -> str:
    return "/chat?" + urlencode({"area": "knowledge", "tab": tab, "workspace_id": workspace_id, **params})


def _signal(kind: str, subject: str, reason: str, evidence: list[str], href: str, *material: object) -> Signal:
    keys = list(dict.fromkeys(evidence))
    return {"kind": kind, "subject": subject, "reason": reason, "evidence": keys[:MAX_EVIDENCE], "href": href,
            "version": _version(kind, *material)}


def _named(prefix: str, citation: ResolvedCitation | None) -> str:
    if citation is None:
        return prefix
    title = " ".join(remove_unsafe_chars(citation.source_title, allow_line_breaks=False).split())
    title = redact_secret_text(title, max_chars=_MAX_TITLE_CHARS)
    return f"{prefix}: {title}" if title else prefix


async def _cases(db: AsyncSession, auth: AuthorizedWorkspace, status=None) -> list[dict[str, Any]]:
    # Due cases come first.
    items: list[dict[str, Any]] = []
    cursor = 0
    for _ in range(MAX_CASE_PAGES):
        page = await list_cases(db, auth, cursor)
        items += page["items"]
        if page["next_cursor"] is None:
            break
        cursor = int(page["next_cursor"])
    else:
        incomplete(status, "limit")
    return [item for item in items if item["reason"] != "retired"]


async def _citations(db: AsyncSession, auth: AuthorizedWorkspace, keys: set[str]) -> dict[str, ResolvedCitation]:
    return await resolve_citations(db, auth.project_id, tuple(sorted(keys)), principal_keys=auth.principal_keys)


def _case_signals(auth: AuthorizedWorkspace, cases: list, cited: dict[str, ResolvedCitation]) -> list[Signal]:
    href = _href(auth.project_id, "knowledgeMemory")
    found = []
    for case in cases:
        key, current = case["evidence_key"], case["current_key"]
        subject = _named("Reviewed statement", cited.get(current))
        if case["reason"] == "changed":
            # The head revision, not the review version: claiming a case changes nothing about its evidence.
            head = case["version"].partition(".")[0]
            reason = ("The source has a newer revision than the one that was verified." if current
                      else "The verified passage is no longer in the current revision of its source.")
            found.append(_signal("evidence_changed", subject, reason, [key, *([current] if current else [])], href,
                                 case["id"], key, current, head))
        elif case["reason"] == "expired":
            reason = f"The verification was valid until {case['valid_until']}."
            found.append(_signal("evidence_expired", subject, reason, [key], href,
                                 case["id"], key, case["valid_until"]))
    return found


def _normalized(text: str) -> str:
    return " ".join(text.split()).casefold()


# Reviewers confirmed different corrections of the same statement.
def _correction_conflicts(auth: AuthorizedWorkspace, cases: list, cited: dict[str, ResolvedCitation]) -> list[Signal]:
    groups: dict[str, list] = {}
    for case in cases:
        groups.setdefault(_normalized(case["quote"]), []).append(case)
    found = []
    for quote, group in groups.items():
        claims = sorted({(_normalized(case["correction"]), case["evidence_key"]) for case in group})
        if len({correction for correction, _ in claims}) < 2:
            continue
        citation = next((cited[c["current_key"]] for c in group if c["current_key"] in cited), None)
        found.append(_signal(
            "decision_conflict", _named("Corrected statement", citation),
            "The same wording has different confirmed corrections. Compare their contexts.", [key for _, key in claims],
            _href(auth.project_id, "knowledgeMemory"), quote, claims))
    return found


async def _recent_passages(db: AsyncSession, auth: AuthorizedWorkspace, status=None) -> list[tuple[str, str]]:
    recent = (current_revisions(auth.project_id, auth.principal_keys)
              .order_by(Revision.created_at.desc(), Revision.id).limit(MAX_REVISIONS).correlate(None))
    if status is not None and await db.scalar(recent.offset(MAX_REVISIONS).limit(1)) is not None:
        incomplete(status, "limit")
    rows = await db.execute(
        readable_spans(auth.project_id, auth.principal_keys)
        .with_only_columns(Span.evidence_key, Span.text, Span.span_ordinal, maintain_column_froms=True)
        .where(Span.revision_id.in_(recent), Span.span_ordinal <= MAX_SPANS_PER_REVISION + 1)
        .order_by(Revision.created_at.desc(), Revision.id, Span.span_ordinal))
    passages = []
    for key, text, ordinal in rows:
        if ordinal > MAX_SPANS_PER_REVISION:
            incomplete(status, "limit")
        else:
            passages.append((key, text))
    return passages


# Each revision on its own: passages of different sources may concern different subjects.
def _assessed(passages: list[tuple[str, str]]) -> list[tuple[str, list[str], list[str]]]:
    today = current_day()
    found = []
    for _, group in groupby(passages, key=lambda row: row[0].partition(":")[0]):
        context = decision_context(list(group), observed_on=today, limit=MAX_SPANS_PER_REVISION)
        state = context["assessment"]["validity_state"] if context else None
        if state not in {"contradictory", "stated_interval_ended"}:
            continue
        links = context["assessment"]["chains"][0]["links"]
        inconsistent = [row["evidence_key"] for row in context["signals"] if row["validity"] == "inconsistent"]
        keys = [*inconsistent, *(key for link in links.values() for key in link.get("evidence_keys", []))]
        found.append((state, context["assessment"]["reasons"],
                      list(dict.fromkeys(keys or [row["evidence_key"] for row in context["signals"]]))))
    return found


async def _document_signals(db: AsyncSession, auth: AuthorizedWorkspace, status=None) -> list[Signal]:
    # The pattern checks run off the event loop.
    assessed = await asyncio.to_thread(_assessed, await _recent_passages(db, auth, status))
    cited = await _citations(db, auth, {keys[0] for _, _, keys in assessed})
    found = []
    for state, reasons, keys in assessed:
        citation = cited.get(keys[0])
        if citation is None:
            continue
        href = _href(auth.project_id, "knowledgeSources", document=citation.source_id, document_view="page")
        if state == "contradictory":
            told = "; ".join(_CONFLICT_REASONS[reason] for reason in reasons if reason in _CONFLICT_REASONS)
            reason = f"Possible conflict in a documented decision: {told or 'its statements contradict each other'}."
            found.append(_signal("decision_conflict", _named("Documented decision", citation), reason, keys, href,
                                 sorted(keys), sorted(reasons)))
        else:
            found.append(_signal("evidence_expired", _named("Documented decision", citation),
                                 "The validity period stated in the current document has ended.", keys, href,
                                 sorted(keys)))
    return found


async def _gap_signals(db: AsyncSession, auth: AuthorizedWorkspace, status=None) -> list[Signal]:
    answers: dict[str, dict[str, set[str]]] = {}
    for aspect in _GAP_ASPECTS:
        where = parse_feedback_filter(aspect=aspect, limit=MAX_FEEDBACK)
        feedback = await list_feedback(db, authorized=auth, where=where)
        if len(feedback) >= MAX_FEEDBACK:
            incomplete(status, "limit")
        for row in feedback:
            # As in the feedback summary: a person's own rating that was not withdrawn.
            if (row["aspects"].get(aspect) != "disliked" or row["author_class"] != "human_stated"
                    or row["memory_state"] not in RECALLABLE_STATES):
                continue
            answers.setdefault(row["message_id"], {}).setdefault(aspect, set()).add(row["id"])
    found = []
    for message_id, aspects in answers.items():
        named = " and ".join(label for aspect, label in _GAP_ASPECTS.items() if aspect in aspects)
        ids = sorted(set().union(*aspects.values()))
        found.append(_signal(
            "knowledge_gap", f"Answer feedback: {named}", f"Feedback flags a problem with this answer’s {named}.",
            ids, _href(auth.project_id, "knowledgeMemory"), message_id, ids, sorted(aspects)))
    return found


# Signals for a knowledge reviewer of this Workspace. Anyone else gets an empty list.
async def knowledge_signals(db: AsyncSession, user: User, workspace_id: str, *, status=None) -> list[dict]:
    try:
        auth = await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=True)
    except (WorkspaceNotAccessibleError, WorkspaceWriteForbiddenError):
        return []
    cases = await _cases(db, auth, status)
    cited = await _citations(db, auth, {case["current_key"] for case in cases if case["current_key"]})
    found = [*_correction_conflicts(auth, cases, cited), *_case_signals(auth, cases, cited),
             *await _document_signals(db, auth, status), *await _gap_signals(db, auth, status)]
    # A cap per kind, so many signals of one kind never hide another.
    if any(sum(s["kind"] == kind for s in found) > MAX_PER_KIND for kind in _KINDS):
        incomplete(status, "limit")
    return [signal for kind in _KINDS for signal in [s for s in found if s["kind"] == kind][:MAX_PER_KIND]]


__all__ = ["knowledge_signals"]
