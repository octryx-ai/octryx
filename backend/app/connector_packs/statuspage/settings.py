PRESET = {
    "label": "Statuspage.io",
    "description": "Atlassian Statuspage connector for incidents and component health.",
    "fields": [
        "statuspage_url",
        "statuspage_api_key",
        "statuspage_page_id",
        "statuspage_allowed_page_ids",
        "statuspage_allowed_component_ids",
        "statuspage_web_url",
    ],
    "secret_fields": ["statuspage_api_key"],
    "tools": [
        {"name": "create_incident", "description": "Create a Statuspage incident"},
        {"name": "update_incident", "description": "Update a Statuspage incident"},
        {"name": "resolve_incident", "description": "Resolve a Statuspage incident"},
        {"name": "list_components", "description": "List Statuspage components"},
        {"name": "update_component_status", "description": "Update Statuspage component status"},
    ],
    "example": {
        "statuspage_url": "https://api.statuspage.io",
        "statuspage_api_key": "statuspage-api-key",
        "statuspage_page_id": "page-123",
        "statuspage_allowed_page_ids": ["page-123"],
        "statuspage_allowed_component_ids": ["component-api", "component-db"],
        # The public status page the components are shown on; optional, enables source links.
        "statuspage_web_url": "https://status.example.com",
    },
}
