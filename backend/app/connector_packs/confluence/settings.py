PRESET = {
    "label": "Confluence",
    "description": (
        "Confluence Cloud or Server/Data Center: base URL, authentication and explicit space/page allowlists."
    ),
    "fields": [
        "confluence_url",
        "confluence_auth_mode",
        "confluence_username",
        "confluence_password",
        "confluence_token",
        "confluence_oidc_token_url",
        "confluence_oidc_client_id",
        "confluence_oidc_client_secret",
        "confluence_oidc_scope",
        "confluence_oidc_audience",
        "confluence_oidc_client_auth",
        "confluence_allowed_spaces",
        "confluence_allowed_pages",
    ],
    "secret_fields": ["confluence_password", "confluence_token", "confluence_oidc_client_secret"],
    "tools": [
        {"name": "list_confluence_pages", "description": "List pages in an allowed space"},
        {"name": "get_confluence_page", "description": "Get full content of a page"},
        {"name": "search_confluence", "description": "Full-text / CQL search"},
        {"name": "create_confluence_page", "description": "Create a new page in an allowed space"},
        {"name": "update_confluence_page", "description": "Update content or title of a page"},
        {"name": "add_confluence_comment", "description": "Add a comment to a page"},
    ],
    "example": {
        "confluence_auth_mode": "oidc_client_credentials",
        "confluence_oidc_client_auth": "client_secret_post",
        "confluence_allowed_spaces": [
            {"space_key": "SPACE1", "enabled": True},
        ],
        "confluence_allowed_pages": [
            {"id": "12345", "title": "Page 1", "space_key": "SPACE1", "enabled": True, "include_children": True},
            {"id": "67890", "title": "Page 2", "space_key": "SPACE1", "enabled": False},
        ],
    },
}
