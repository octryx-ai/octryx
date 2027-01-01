"""Check the answer, workspace and readable evidence on each correction request."""

from __future__ import annotations

from dataclasses import dataclass

from octryx_knowledge.corrections import check_answer
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Message, Session, User
from ....models.project.knowledge_answer_correction import CorrectionCategory, CorrectionState
from ....models.project.knowledge_answer_correction import KnowledgeAnswerCorrection as Row
from ....models.project.knowledge_verification import KnowledgeVerification as Review
from ....time_utils import utc_now
from ...redaction_policy import redact_secret_text
from ..access.authorization import AuthorizedWorkspace, authorize_workspace
from ..display.original_view import revision_origin
from ..ledger.citations import ResolvedCitation, resolve_citations
from ..ledger.errors import WorkspaceNotAccessibleError
from ..retrieval.contracts import is_valid_evidence_id
from ..text_safety import remove_unsafe_chars
from .cited_evidence import cited_evidence_keys, resolved_answer
from .contract import CorrectionRefusedError, answer_digest, checked_texts, fingerprint

MAX_CORRECTIONS_PER_ANSWER = 50
MAX_SNIPPET_CHARS = 2000


@dataclass(frozen=True, slots=True)
class CorrectableAnswer:
    message_id: str
    user_id: str
    text: str
    authorized: AuthorizedWorkspace

    @property
    def answer_hash(self) -> str:
        return answer_digest(self.text)


async def open_answer(
    db: AsyncSession, *, user: User, session_id: str, message_id: str, for_write: bool = False
) -> CorrectableAnswer:
    statement = (
        select(Message.role, Message.content, Session.project_id)
        .join(Session, Session.id == Message.session_id)
        .where(Message.id == message_id, Session.id == session_id, Session.user_id == user.id)
    )
    if for_write:
        # The answer can neither change nor go away between its digest check and the write.
        statement = statement.with_for_update(of=Message)
    row = (await db.execute(statement)).one_or_none()
    if row is None:
        raise CorrectionRefusedError("answer_not_found")
    if row.role != "assistant":
        raise CorrectionRefusedError("assistant_answer_required")
    if not row.project_id:
        raise CorrectionRefusedError("workspace_required")
    try:
        authorized = await authorize_workspace(db, current_user=user, workspace_id=row.project_id)
    except WorkspaceNotAccessibleError:
        raise CorrectionRefusedError("answer_not_found") from None
    return CorrectableAnswer(message_id, str(user.id), row.content or "", authorized)


async def _readable(db: AsyncSession, answer: CorrectableAnswer, keys: set[str]) -> dict[str, ResolvedCitation]:
    authorized = answer.authorized
    return await resolve_citations(
        db, authorized.project_id, tuple(sorted(keys)), principal_keys=authorized.principal_keys
    )


async def _require_cited(db: AsyncSession, answer: CorrectableAnswer, key: str) -> None:
    if not is_valid_evidence_id(key) or not await cited_evidence_keys(db, answer.authorized, answer.text, only=key):
        raise CorrectionRefusedError("evidence_unavailable")


def _visible(answer: CorrectableAnswer):
    return and_(
        Row.message_id == answer.message_id,
        ~select(Review.case_id).where(
            Review.case_id == Row.id,
            or_(Review.retired.is_(True), Review.valid_until <= utc_now().date(),
                Review.verified_key != Row.evidence_key),
        ).exists(),
        Row.project_id == answer.authorized.project_id,
        or_(Row.user_id == answer.user_id, Row.state == CorrectionState.CONFIRMED.value),
    )


async def _correction(db: AsyncSession, answer: CorrectableAnswer, correction_id: str) -> Row:
    row = (
        await db.execute(
            select(Row).where(Row.id == correction_id, _visible(answer)).execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if row is None:
        raise CorrectionRefusedError("correction_not_found")
    return row


def _view(row: Row) -> dict[str, str]:
    return {"id": row.id, "quote": row.quote, "correction": row.correction, "evidence_key": row.evidence_key,
            "category": row.category, "state": row.state, "answer_hash": row.answer_hash}


async def list_corrections(db: AsyncSession, answer: CorrectableAnswer) -> dict[str, object]:
    rows = (
        await db.execute(select(Row).where(_visible(answer)).order_by(Row.created_at, Row.id)
                         .execution_options(populate_existing=True))
    ).scalars().all()
    # A correction repeats what its source says, so it is shown only while that source is current and readable.
    readable = await _readable(db, answer, {row.evidence_key for row in rows})
    return {
        "items": [_view(row) for row in rows if row.evidence_key in readable and row.answer_hash == answer.answer_hash],
        "answer_hash": answer.answer_hash,
        "evidence_keys": await cited_evidence_keys(db, answer.authorized, answer.text),
    }


async def create_draft(
    db: AsyncSession, answer: CorrectableAnswer, *, quote: str, correction: str, evidence_key: str, answer_hash: str,
    category: str = CorrectionCategory.OTHER.value,
) -> dict[str, str]:
    if answer_hash != answer.answer_hash:
        raise CorrectionRefusedError("answer_changed")
    quote, correction = checked_texts(answer.text, quote=quote, correction=correction)
    await _require_cited(db, answer, evidence_key)
    content = {"quote": quote, "correction": correction, "evidence_key": evidence_key, "answer_hash": answer_hash,
               "category": category}
    identity = {"message_id": answer.message_id, "user_id": answer.user_id,
                "project_id": answer.authorized.project_id, "fingerprint": fingerprint(**content)}
    same = select(Row).filter_by(**identity).execution_options(populate_existing=True)
    row = (await db.execute(same)).scalar_one_or_none()
    if row is None:
        stored = await db.scalar(select(func.count()).select_from(Row).where(
            Row.message_id == answer.message_id,
        ~select(Review.case_id).where(
            Review.case_id == Row.id,
            or_(Review.retired.is_(True), Review.valid_until <= utc_now().date(),
                Review.verified_key != Row.evidence_key),
        ).exists(), Row.user_id == answer.user_id))
        if stored >= MAX_CORRECTIONS_PER_ANSWER:
            raise CorrectionRefusedError("too_many_corrections")
        # Of two simultaneous equal drafts the later one inserts nothing and reads the earlier.
        insert = postgresql_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
        await db.execute(insert(Row.__table__).values(**identity, **content)
                         .on_conflict_do_nothing(index_elements=list(identity)))
        row = (await db.execute(same)).scalar_one()
    view = _view(await _correction(db, answer, row.id))
    await db.commit()
    return view


async def confirm_correction(db: AsyncSession, answer: CorrectableAnswer, correction_id: str) -> dict[str, str]:
    row = await _correction(db, answer, correction_id)
    if row.answer_hash != answer.answer_hash:
        raise CorrectionRefusedError("answer_changed")
    await _require_cited(db, answer, row.evidence_key)
    # Repeating a confirmation changes nothing and keeps the first confirmation's time.
    await db.execute(
        update(Row)
        .where(Row.id == row.id, Row.user_id == answer.user_id, Row.state == CorrectionState.DRAFT.value)
        .values(state=CorrectionState.CONFIRMED.value, confirmed_at=utc_now())
        .execution_options(synchronize_session=False)
    )
    view = _view(await _correction(db, answer, correction_id))
    await db.commit()
    return view


async def check_candidate(
    db: AsyncSession, answer: CorrectableAnswer, correction_id: str, *, candidate: str
) -> dict[str, str]:
    row = await _correction(db, answer, correction_id)
    if row.answer_hash != answer.answer_hash:
        raise CorrectionRefusedError("answer_changed")
    if row.evidence_key not in await _readable(db, answer, {row.evidence_key}):
        raise CorrectionRefusedError("evidence_unavailable")
    if row.state != CorrectionState.CONFIRMED.value:
        raise CorrectionRefusedError("correction_not_found")
    candidate = await resolved_answer(db, answer.authorized, candidate, row.evidence_key)
    return {"state": check_answer(quote=row.quote, correction=row.correction, answer=candidate,
                                  evidence_key=row.evidence_key)}


async def evidence_snippet(db: AsyncSession, answer: CorrectableAnswer, key: str) -> dict[str, object]:
    await _require_cited(db, answer, key)
    citation = (await _readable(db, answer, {key})).get(key)
    if citation is None:
        raise CorrectionRefusedError("evidence_unavailable")
    visible = remove_unsafe_chars(citation.text, allow_line_breaks=True)
    # Only what the source itself recorded; our own import time is never shown as its date.
    origin = await revision_origin(db, answer.authorized, citation.revision_id)
    return {"text": redact_secret_text(visible, max_chars=MAX_SNIPPET_CHARS),
            "source_changed_at": origin.source_changed_at,
            "products": list(citation.products), "version": citation.version}


__all__ = [
    "MAX_CORRECTIONS_PER_ANSWER",
    "CorrectableAnswer",
    "check_candidate",
    "confirm_correction",
    "create_draft",
    "evidence_snippet",
    "list_corrections",
    "open_answer",
]
