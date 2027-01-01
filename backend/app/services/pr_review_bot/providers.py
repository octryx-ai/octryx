"""What differs per platform for the review bot, as the installed provider packages declare it: the governed tools, how
they name a pull request, and how the platform names a person. A provider that is not installed is in no table."""

from __future__ import annotations

from ...connector_registry import provider_modules
from .provider_contract import ReviewBot

BOTS: dict[str, ReviewBot] = {
    key: module.BOT for key, module in provider_modules("review_bot", point="review.bot").items()
}
LIST_TOOLS = {key: bot.list_tool for key, bot in BOTS.items()}
POST_TOOLS = {key: bot.post_tool for key, bot in BOTS.items()}
CI_TOOLS = {key: bot.ci_tool for key, bot in BOTS.items()}
#: Platforms where the commenter's repository permission is read (``permissions_for``); elsewhere it is ``unknown``.
PERMISSION_PROVIDERS = frozenset(key for key, bot in BOTS.items() if bot.permissions)
NO_PROVIDER = "no repository of an installed provider"


def pr_key(provider: str) -> str:
    return BOTS[provider].pr_argument


def mention(provider: str, author: str) -> str:
    bot = BOTS.get(provider)
    return f"@{author}" if bot is not None and bot.mentions else str(author)


__all__ = ["BOTS", "CI_TOOLS", "LIST_TOOLS", "NO_PROVIDER", "PERMISSION_PROVIDERS", "POST_TOOLS", "mention", "pr_key"]
