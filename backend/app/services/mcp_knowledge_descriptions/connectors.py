"""Descriptions of the web and custom REST tools and of the installed connectors' tools."""

from __future__ import annotations

from collections.abc import Mapping

from app.connector_registry import providers

from ..provider_contributions import contributions
from .notes import WORKSPACE_NOTE, read_note

_PLATFORM_TEXTS = {
    "web_fetch": (
        "Fetch one public URL as markdown (default), text or html (max 2 MB). Blocked sources are refused; "
        "a trusted_only Workspace fetches only trusted sources. Read-only."
    ),
    "rest_operations": (
        "List the custom REST API operations you may use in this Workspace: name, description, class (read or "
        "write) and the parameters to pass to rest_call. query narrows by name or description."
    ),
    "rest_call": (
        "Call one custom REST API operation from rest_operations with its arguments. Octryx applies your access "
        "and data scope and holds the credentials. A write returns approval_required with an approval_id: a "
        "person approves it in Octryx, then repeat exactly the same call (needs the knowledge:write scope)."
    ),
}

_TEXTS = [texts for _key, texts in sorted(contributions("app.services.mcp_providers", "texts").items(),
                                          key=lambda row: providers()[row[0]].knowledge_order)]
_READ_NOTE = read_note([texts.subject for texts in _TEXTS if texts.subject])

CONNECTOR_DESCRIPTIONS = {
    **{name: text + WORKSPACE_NOTE for name, text in _PLATFORM_TEXTS.items()},
    **{name: text + (_READ_NOTE if texts.subject else WORKSPACE_NOTE)
       for texts in _TEXTS for name, text in texts.tools.items()},
}
#: Connector tools described by their built-in definition.
CONNECTOR_BUILT_INS = tuple(name for texts in _TEXTS for name in texts.built_in)

_REPOSITORY_EXAMPLE = ("pull requests",) if any(spec.repository for spec in providers().values()) else ()
#: What ``tool_search`` gives as example keywords: only what this installation can find.
SEARCH_EXAMPLES = (*(texts.search_example for texts in _TEXTS if texts.search_example), *_REPOSITORY_EXAMPLE) or (
    "work item",)


def with_provider_phrases(descriptions: Mapping[str, str]) -> dict[str, str]:
    result = dict(descriptions)
    for texts in _TEXTS:
        for name, phrases in texts.phrases.items():
            for neutral, named in phrases if name in result else ():
                if result[name].count(neutral) != 1:
                    raise ValueError(f"{name}: its description must hold {neutral!r} once")
                result[name] = result[name].replace(neutral, named)
    return result


__all__ = ["CONNECTOR_BUILT_INS", "CONNECTOR_DESCRIPTIONS", "SEARCH_EXAMPLES", "with_provider_phrases"]
