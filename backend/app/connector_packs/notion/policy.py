"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"notion": ("notion_token", "notion_workspace", "notion_allowed_pages", "notion_allowed_databases")}

OWNERS = {"get_notion_page": "notion", "search_notion_pages": "notion"}

SHARED_TOOLS = ("get_notion_page", "search_notion_pages")

LIST_FIELDS = {"notion_allowed_databases": (), "notion_allowed_pages": ()}

BREAKER_TERMS = (10, ('notion',))
