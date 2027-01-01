"""Lookup supplied by the channel that receives a reply."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol


class ReplyTool(Protocol):
    name: str

    async def execute(self, params: dict[str, Any], context: Any) -> dict[str, Any]: ...


ReplyToolLookup = Callable[[str], ReplyTool | None]
