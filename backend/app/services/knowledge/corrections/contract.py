"""The answer-correction contract: bounded texts without secrets, the answer digest and the fixed refusals."""

from __future__ import annotations

import hashlib
import json

from ....models.project.knowledge_answer_correction import MAX_CORRECTION_TEXT_CHARS
from ..memory.text_guard import contains_secret
from ..text_safety import has_unsafe_chars

# reason -> (HTTP status, message). No message repeats a submitted or stored text.
REFUSALS: dict[str, tuple[int, str]] = {
    "answer_not_found": (404, "Answer not found."),
    "correction_not_found": (404, "Correction not found."),
    # One refusal for uncited, outdated, foreign and restricted sources, so none of them can be told apart.
    "evidence_unavailable": (404, "This source is not a current, readable source cited by the answer."),
    "assistant_answer_required": (409, "Only assistant answers can be corrected."),
    "workspace_required": (409, "This chat has no Workspace; a correction needs one."),
    "answer_changed": (409, "The answer changed since it was read. Reload it and try again."),
    "too_many_corrections": (409, "This answer already has the maximum number of corrections."),
    "quote_not_in_answer": (422, "The quote must be an exact part of the answer."),
    "correction_unchanged": (422, "The correction must differ from the quote."),
    "invalid_text": (422, "The text was empty, too long, or contained invisible control characters."),
    "secret_detected": (422, "Corrections never store credentials or secrets; restate it without the secret value."),
}


class CorrectionRefusedError(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        self.http_status, self.message = REFUSALS[reason]
        super().__init__(reason)


def answer_digest(answer: str) -> str:
    return hashlib.sha256(answer.encode("utf-8")).hexdigest()


def fingerprint(*, answer_hash: str, evidence_key: str, quote: str, correction: str, category: str) -> str:
    content = json.dumps([answer_hash, evidence_key, quote, correction, category])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _require_safe(text: str) -> None:
    if (not text.strip() or len(text) > MAX_CORRECTION_TEXT_CHARS
            or has_unsafe_chars(text, allow_line_breaks=True)):
        raise CorrectionRefusedError("invalid_text")
    if contains_secret(text):
        raise CorrectionRefusedError("secret_detected")


def checked_texts(answer: str, *, quote: str, correction: str) -> tuple[str, str]:
    # The quote stays as sent, because it has to be found verbatim.
    correction = correction.strip()
    _require_safe(quote)
    _require_safe(correction)
    if quote not in answer:
        raise CorrectionRefusedError("quote_not_in_answer")
    if quote.split() == correction.split():
        raise CorrectionRefusedError("correction_unchanged")
    return quote, correction


__all__ = ["REFUSALS", "CorrectionRefusedError", "answer_digest", "checked_texts", "fingerprint"]
