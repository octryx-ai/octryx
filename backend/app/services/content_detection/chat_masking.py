"""A policy's mask obligation over chat messages: their text and text blocks, one numbering for the whole request."""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .examination import RequestBudget
from .masking import PlaceholderSpans
from .scanner import DetectorSet
from .transport import mask_run


@dataclass(frozen=True, slots=True)
class MaskedRequest:
    body: Any
    masked: int
    withheld: int
    placeholders: PlaceholderSpans = field(default_factory=PlaceholderSpans)


def _blocks(content: Any, apply: Callable[[dict[str, Any]], None]) -> Any:
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                apply(block)
    return content


def mask_chat_messages(messages: list[Mapping[str, Any]], detectors: DetectorSet, mask: frozenset[str],
                       style: str | None, budget: RequestBudget | None = None) -> MaskedRequest:
    run = mask_run(detectors, mask, style, budget=budget)
    changed = copy.deepcopy([dict(item) for item in messages])

    def part(block: dict[str, Any]) -> None:
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            block["text"] = run.text(block["text"])

    for message in changed:
        if isinstance(message.get("content"), str):
            message["content"] = run.text(message["content"])
        else:
            _blocks(message.get("content"), part)
    return MaskedRequest(changed, run.masked, run.withheld, run.placeholders)


__all__ = ["MaskedRequest", "mask_chat_messages"]
