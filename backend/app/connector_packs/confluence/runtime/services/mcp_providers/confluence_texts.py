"""Descriptions of the Confluence tools on the Knowledge MCP."""

from .contract import ProviderTexts

TEXTS = ProviderTexts(search_example="confluence page", tools={
    "search_confluence": (
        "Search the Workspace's Confluence pages by full text or CQL, restricted to its allowed spaces "
        "and pages. Read-only."
    ),
    "get_confluence_page": "Read an allowed Confluence page by id or title. Read-only.",
    "list_confluence_page_updates": (
        "List the Confluence pages new, changed or removed in the last days (1-90), as recorded by the "
        "Workspace's Confluence Source Sync. Read-only."
    ),
})
