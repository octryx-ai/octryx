"""Acceptance fields on an imported issue before normalization."""

from collections.abc import Mapping


def has_acceptance(source_fields: Mapping[str, object]) -> bool:
    raw = source_fields.get("raw")
    fields = raw.get("fields") if isinstance(raw, Mapping) else None
    return isinstance(fields, Mapping) and any(
        str(fields.get(key) or "").strip() for key in ("acceptanceCriteria", "customfield_acceptance_criteria")
    )
