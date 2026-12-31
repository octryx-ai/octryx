PRESET = {
    "label": "SharePoint",
    "description": "SharePoint or Microsoft Graph access for sites, drives and lists.",
    "fields": [
        "sharepoint_url",
        "sharepoint_tenant_id",
        "sharepoint_client_id",
        "sharepoint_client_secret",
        "sharepoint_site_paths",
    ],
    "secret_fields": ["sharepoint_client_secret"],
    "tools": [
        {"name": "search_sharepoint", "description": "Search SharePoint sites via Microsoft Graph"},
        {"name": "list_sharepoint_site_pages", "description": "List pages of an allowed SharePoint site"},
    ],
    "example": {
        "sharepoint_url": "https://company.sharepoint.com",
        "sharepoint_tenant_id": "tenant-id",
        "sharepoint_client_id": "client-id",
        "sharepoint_client_secret": "client-secret",
        "sharepoint_site_paths": ["/sites/sample-app"],
    },
}
