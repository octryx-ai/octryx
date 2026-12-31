"""The closed order of the capability classes and what a ceiling covers."""

from __future__ import annotations

#: Closed order of the capability classes; a ceiling caps, never grants.
CLASS_ORDER: tuple[str, ...] = ("read_only", "change", "deliver")


def class_rank(value: object) -> int:
    text = str(value or "read_only")
    return CLASS_ORDER.index(text) if text in CLASS_ORDER else 0


def ceiling_covers(ceiling: object, capability_class: object) -> bool:
    return class_rank(ceiling) >= class_rank(capability_class)


__all__ = ["CLASS_ORDER", "ceiling_covers", "class_rank"]
