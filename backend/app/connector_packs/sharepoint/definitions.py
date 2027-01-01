"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("integrations", 5, {
        "search_sharepoint": {
            "type": "function",
            "function": {
                "name": "search_sharepoint",
                "description": "Search SharePoint sites via Microsoft Graph",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            },
        },
    }),
    ("integrations", 6, {
        "list_sharepoint_site_pages": {
            "type": "function",
            "function": {
                "name": "list_sharepoint_site_pages",
                "description": "List pages for an allowed SharePoint site path",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "site_path": {"type": "string", "description": "SharePoint site path like /sites/sample-app"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
