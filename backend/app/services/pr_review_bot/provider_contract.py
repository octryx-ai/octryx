"""What an installed provider package tells the review bot about its platform (its ``review_bot`` module, ``BOT``)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


def answered_checks(answer: dict[str, Any]) -> list[dict[str, Any]]:
    return [check for check in answer.get("checks") or [] if isinstance(check, dict)]


def plain_suggestion(fence: str, text: str, above: int) -> str:
    # A suggested change as a code block, for a platform without suggestions that apply on a click.
    return f"Suggested change:\n\n{fence}\n{text}\n{fence}"


@dataclass(frozen=True, slots=True)
class ReviewBot:
    list_tool: str
    post_tool: str
    ci_tool: str
    pr_argument: str
    checks: Callable[[dict[str, Any]], list[dict[str, Any]]] = answered_checks
    #: The fence, the suggested text and how many lines above the comment's line it replaces.
    suggestion: Callable[[str, str, int], str] = plain_suggestion
    mentions: bool = False
    permissions: bool = False
    account_ids: bool = False
    old_side_lines: bool = False  # a comment on an unchanged line also names the line's old-side number


__all__ = ["ReviewBot", "answered_checks", "plain_suggestion"]
