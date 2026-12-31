"""Review confirmed statements against the same source, never a similarly named document."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from octryx_knowledge.corrections import check_answer
from octryx_knowledge.verification import review_reason
from sqlalchemy import and_, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased
from sqlalchemy.orm.exc import StaleDataError

from ....models import Message, Session, User
from ....models.project.knowledge_answer_correction import KnowledgeAnswerCorrection as Correction
from ....models.project.knowledge_evidence import REVISION_STATE_PROJECTED, REVISION_STATE_SUPERSEDED
from ....models.project.knowledge_verification import KnowledgeVerification as Review
from ....time_utils import utc_now
from ...redaction_policy import redact_secret_text
from ..corrections.contract import answer_digest
from ..ledger.current_reads import Head, Revision, Span, current_revisions
from ..text_safety import remove_unsafe_chars

PAGE = 30


class ReviewConflictError(Exception):
    pass


@dataclass
class Case:
    correction: Correction
    review: Review | None
    reviewer: str | None
    previous: str | None
    current: str | None
    current_key: str | None
    head: str

    @property
    def key(self):
        return self.review.verified_key if self.review else self.correction.evidence_key

    @property
    def version(self):
        return f"{self.head}.{self.review.version if self.review else self.correction.id}"

    @property
    def reason(self):
        return review_reason(verified_key=self.key, current_key=self.current_key,
                             valid_until=self.review.valid_until if self.review else None,
                             today=utc_now().date(), retired=bool(self.review and self.review.retired))

    def item(self):
        return dict(id=self.correction.id, quote=self.correction.quote, correction=self.correction.correction,
                    evidence_key=self.key, current_key=self.current_key, reason=self.reason,
                    reviewer=self.reviewer, valid_until=self.review.valid_until if self.review else None,
                    version=self.version)

    def evidence(self):
        def safe(value):
            if value is None:
                return None
            return redact_secret_text(remove_unsafe_chars(value, allow_line_breaks=True), max_chars=2000)

        return dict(previous=safe(self.previous), current=safe(self.current),
                    current_key=self.current_key, version=self.version)

    def check(self, answer):
        return check_answer(quote=self.correction.quote, correction=self.correction.correction,
                            evidence_key=self.key, answer=answer)


def _query(auth, *, preview=False):
    # Only a live projected head whose ACL still permits this reviewer unlocks the case.
    # A matching ordinal is a candidate for review, never an automatic renewal.
    new = aliased(Span)
    project = auth.project_id
    key = func.coalesce(Review.verified_key, Correction.evidence_key)
    due = case((Review.retired.is_(True), 2), (new.evidence_key.is_(None), 0), (key != new.evidence_key, 0),
               (Review.valid_until <= utc_now().date(), 0), else_=1)
    columns = [Correction, Review, User.username, new.evidence_key, Head.current_revision_id, Message.content]
    if preview:
        # Current permissions cannot establish historical access. Never select superseded text.
        columns.extend([case((Span.evidence_key == new.evidence_key, Span.text)), new.text])
    return (select(*columns).select_from(Correction)
            .join(Message, Message.id == Correction.message_id)
            .join(Session, Session.id == Message.session_id)
            .outerjoin(Review, and_(Review.case_id == Correction.id, Review.project_id == project))
            .outerjoin(User, User.id == Review.reviewer_id)
            .join(Span, and_(Span.project_id == project, Span.evidence_key == key))
            .join(Revision, Revision.id == Span.revision_id)
            .join(Head, Head.source_id == Revision.source_id)
            .outerjoin(new, and_(new.project_id == project, new.revision_id == Head.current_revision_id,
                                 new.span_ordinal == Span.span_ordinal))
            .where(Correction.project_id == project, Correction.state == "confirmed",
                   Message.role == "assistant", Session.project_id == project,
                   Revision.project_id == project, Head.project_id == project,
                   Revision.state.in_([REVISION_STATE_PROJECTED, REVISION_STATE_SUPERSEDED]),
                   Head.current_revision_id.in_(current_revisions(project, auth.principal_keys)))
            .order_by(due, Correction.id))


def _case(row):
    if row is None:
        return None
    correction, review, reviewer, current_key, head, content, *texts = row
    if answer_digest(content or "") != correction.answer_hash:
        return None
    previous, current = texts or ("", None)
    return Case(correction, review, reviewer, previous, current, current_key, head)


async def list_cases(db, auth, cursor):
    rows = (await db.execute(_query(auth).offset(cursor).limit(PAGE + 1))).all()
    return {"items": [case.item() for row in rows[:PAGE] if (case := _case(row))],
            "next_cursor": str(cursor + PAGE) if len(rows) > PAGE else None}


async def get_case(db, auth, case_id, *, lock=False):
    statement = _query(auth, preview=True).where(Correction.id == case_id)
    if lock:
        statement = statement.with_for_update(of=[Correction, Head, Message])
    return _case((await db.execute(statement)).one_or_none())


async def review(db, auth, item, *, action: str, valid_until: date | None, version: str):
    if not auth.actor_id or item.version != version or item.reason == "retired":
        raise ReviewConflictError
    if action == "verify":
        if not item.current_key or not valid_until or valid_until <= utc_now().date():
            raise ReviewConflictError
    elif action not in {"claim", "retire"} or valid_until is not None:
        raise ReviewConflictError
    row = item.review
    if not row:
        row = Review(case_id=item.correction.id, project_id=auth.project_id, verified_key=item.key)
        db.add(row)
    row.reviewer_id = auth.actor_id
    row.version = str(uuid.uuid4())
    row.reviewed_at = utc_now()
    if action == "verify":
        row.valid_until = valid_until
        row.verified_key = item.current_key
    elif action == "retire":
        row.retired = True
    try:
        await db.flush()
    except (IntegrityError, StaleDataError) as exc:
        raise ReviewConflictError from exc
    fresh = await get_case(db, auth, item.correction.id)
    if not fresh or fresh.head != item.head:
        raise ReviewConflictError
    return fresh.item()
