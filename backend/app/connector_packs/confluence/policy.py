"""Provider activation and tool policy metadata."""

ALIASES = {"confluence": ("atlassian-confluence", "atlassian_confluence", "confluence")}

CONFIG_KEYS = {
    "confluence": (
        "confluence_url",
        "confluence_space_key",
        "confluence_allowed_spaces",
        "confluence_allowed_pages",
        "confluence_root_page_id",
    )
}

OWNERS = {
    "list_confluence_pages": "confluence",
    "get_confluence_page": "confluence",
    "search_confluence": "confluence",
    "create_confluence_page": "confluence",
    "update_confluence_page": "confluence",
    "add_confluence_comment": "confluence",
}

WRITE_TARGETS = {"confluence_space": ("space_key",), "confluence_page": ("page_id", "parent_page_id")}

WRITES = ("add_confluence_comment", "create_confluence_page", "update_confluence_page")

SUMMARY_TOOLS = {"confluence": ("search_confluence", "list_confluence_page_updates")}

SATISFIES = {"confluence": ("search_confluence", "list_confluence_page_updates")}

SUMMARY_DOMAINS = {
    "list_confluence_pages": ("confluence",),
    "get_confluence_page": ("confluence",),
    "search_confluence": ("confluence",),
    "list_confluence_page_updates": ("confluence",),
}

LIST_FIELDS = {"confluence_allowed_spaces": ("space_key",)}

LABELS = {'confluence': 'Confluence'}

DEFAULT_OBJECTS = {'confluence': 'page'}

AGENT_MARKERS = {"documentation-knowledge": ("confluence",)}

BREAKER_TERMS = (1, ('confluence',))

WORKSPACE_CREDENTIALS = True
CHECK_KNOWLEDGE_CONNECTION = True
PER_SCOPE_CONNECTION = True
CHAT_SYSTEMS = (("confluence", "Confluence"),)
DEFAULT_READ = ("search_confluence", "get_confluence_page", "list_confluence_page_updates")
LIMIT_PARAMS = {"list_confluence_pages": ("limit",), "search_confluence": ("limit",)}
LIVE_READS = ("get_confluence_page", "search_confluence", "list_confluence_pages")
FENCED_READS = ("list_confluence_page_updates",)
DIAGRAM_ICONS = {"confluence": "Confluence_Logo"}


def normalize_page(text):
    from app.services.confluence_connector.storage import normalize_storage_content

    return normalize_storage_content(text)


MARKING = {
    "add_confluence_comment": (("body",), False, normalize_page),
    "create_confluence_page": (("content",), True, normalize_page),
    "update_confluence_page": (("content",), False, normalize_page),
}
