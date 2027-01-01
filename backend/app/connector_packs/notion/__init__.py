"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="notion",
    label="Notion",
    order=17,
    preset="app.connector_packs.notion.settings:PRESET",
    tools=(
        (1121, "search_notion_pages", "app.tools.connectors.notion:SearchNotionPagesTool"),
        (1122, "get_notion_page", "app.tools.connectors.notion:GetNotionPageTool"),
    ),
)
