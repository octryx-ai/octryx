"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("integrations", 3, {
        "search_notion_pages": {
            "type": "function",
            "function": {
                "name": "search_notion_pages",
                "description": "Search pages and databases in Notion",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "filter": {"type": "string", "description": "page or database"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            },
        },
    }),
    ("integrations", 4, {
        "get_notion_page": {
            "type": "function",
            "function": {
                "name": "get_notion_page",
                "description": "Fetch a Notion page and its first child blocks",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_id": {"type": "string"},
                        "limit": {"type": "integer", "description": "Max number of child blocks"},
                    },
                    "required": ["page_id"],
                },
            },
        },
    }),
)
