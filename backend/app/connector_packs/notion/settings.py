PRESET = {
    "label": "Notion",
    "description": "Notion workspace API token and page/database allowlist for documentation and knowledge retrieval.",
    "fields": [
        "notion_token",
        "notion_workspace",
        "notion_allowed_pages",
        "notion_allowed_databases",
    ],
    "secret_fields": ["notion_token"],
    "tools": [
        {"name": "search_notion_pages", "description": "Search Notion pages and databases"},
        {"name": "get_notion_page", "description": "Get Notion page metadata and child blocks"},
    ],
    "example": {
        "notion_token": "notion-integration-token",
        "notion_workspace": "SampleApp Workspace",
        "notion_allowed_pages": ["Incident Handbook", "Runbooks"],
        "notion_allowed_databases": ["Engineering Tasks"],
    },
}
