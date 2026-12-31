"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "sharepoint": (
        "sharepoint_url",
        "sharepoint_tenant_id",
        "sharepoint_client_id",
        "sharepoint_client_secret",
        "sharepoint_access_token",
        "sharepoint_site_paths",
    )
}

OWNERS = {"list_sharepoint_site_pages": "sharepoint", "search_sharepoint": "sharepoint"}

SHARED_TOOLS = ("list_sharepoint_site_pages", "search_sharepoint")

LIST_FIELDS = {"sharepoint_site_paths": ()}

BREAKER_TERMS = (11, ('sharepoint',))
