"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="sharepoint",
    label="SharePoint",
    order=18,
    preset="app.connector_packs.sharepoint.settings:PRESET",
    tools=(
        (1123, "search_sharepoint", "app.tools.connectors.sharepoint:SearchSharePointTool"),
        (1124, "list_sharepoint_site_pages", "app.tools.connectors.sharepoint:ListSharePointSitePagesTool"),
    ),
)
