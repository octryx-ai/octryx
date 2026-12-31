"""The shapes of a provider's MCP texts (``<key>_texts:TEXTS``) and access rule (``<key>_access:ACCESS``)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

# Activation outcomes every rule shares (``None``: active); a rule's own outcomes are its ``refusals``.
DEACTIVATED = "explicit_connector_deactivation"
NOT_CONFIGURED = "connector_not_configured"


@dataclass(frozen=True)
class ProviderTexts:
    tools: Mapping[str, str] = field(default_factory=dict)
    #: What the infrastructure tools read ("cluster"); set, their note also says that a result is data.
    subject: str = ""
    built_in: tuple[str, ...] = ()
    #: Platform tool -> (neutral words, the words that name this provider).
    phrases: Mapping[str, tuple[tuple[str, str], ...]] = field(default_factory=dict)
    search_example: str = ""


@dataclass(frozen=True)
class ProviderAccess:
    activation: Callable[[dict[str, Any]], str | None]
    refusals: Mapping[str, str]
    never_served: frozenset[str] = frozenset()
    #: The admin opt-in key a call ran on, when it has no credentials of its own.
    platform_opt_in: Callable[[dict[str, Any]], str | None] = lambda config: None


def has_content(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is True or (value not in (None, False) and bool(value))


__all__ = ["DEACTIVATED", "NOT_CONFIGURED", "ProviderAccess", "ProviderTexts", "has_content"]
