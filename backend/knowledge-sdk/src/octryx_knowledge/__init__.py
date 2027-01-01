"""Portable evidence identity. A reference never grants read access."""

from dataclasses import asdict, dataclass
from enum import StrEnum
from uuid import UUID

from .schema import SchemaRules

__all__ = ["EvidenceRef", "Resolution", "SchemaRules", "evidence_key"]


class Resolution(StrEnum):
    CURRENT = "current"
    UNAVAILABLE = "unavailable"


def evidence_key(revision_id: str, span_ordinal: int) -> str:
    if type(revision_id) is not str or type(span_ordinal) is not int or span_ordinal < 1:
        raise ValueError("Invalid revision or span ordinal")
    return f"{UUID(revision_id).hex}:{span_ordinal}"


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    source_id: str
    revision_id: str
    span_ordinal: int
    char_start: int
    char_end: int

    def __post_init__(self) -> None:
        if type(self.source_id) is not str or not self.source_id.strip():
            raise ValueError("Missing source identity")
        if (
            type(self.char_start) is not int
            or type(self.char_end) is not int
            or not 0 <= self.char_start <= self.char_end
        ):
            raise ValueError("Invalid character range")
        evidence_key(self.revision_id, self.span_ordinal)

    @property
    def key(self) -> str:
        return evidence_key(self.revision_id, self.span_ordinal)

    def to_dict(self) -> dict[str, str | int]:
        return asdict(self)

    def resolve_against(self, current: "EvidenceRef | None") -> Resolution:
        """Compare only after the host has re-authorized the current ledger row."""
        return Resolution.CURRENT if self == current else Resolution.UNAVAILABLE
