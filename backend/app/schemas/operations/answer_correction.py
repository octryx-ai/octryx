from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ...models.project.knowledge_answer_correction import MAX_CORRECTION_TEXT_CHARS

MAX_CANDIDATE_CHARS = 100_000
Category = Literal["cause", "value", "validity", "source", "other"]


class CorrectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    quote: str = Field(min_length=1, max_length=MAX_CORRECTION_TEXT_CHARS)
    correction: str = Field(min_length=1, max_length=MAX_CORRECTION_TEXT_CHARS)
    evidence_key: str = Field(min_length=1, max_length=128)
    answer_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    category: Category = "other"


class CorrectionConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CorrectionCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    answer: str = Field(min_length=1, max_length=MAX_CANDIDATE_CHARS)


class CorrectionResponse(BaseModel):
    id: str
    quote: str
    correction: str
    evidence_key: str
    # The routes leave the default out, so an absent category means "other".
    category: Category = "other"
    state: Literal["draft", "confirmed"]
    answer_hash: str


class CorrectionListResponse(BaseModel):
    items: list[CorrectionResponse]
    answer_hash: str
    evidence_keys: list[str]


class CorrectionCheckResponse(BaseModel):
    state: Literal["matched", "contradicted", "inconclusive"]


class CorrectionEvidenceResponse(BaseModel):
    text: str
    # The source's own date and scope; empty when the source does not state them.
    source_changed_at: str | None = None
    products: list[str] = Field(default_factory=list)
    version: str | None = None
