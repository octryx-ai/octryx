"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="splunk",
    label="Splunk",
    connection_test="app.services.connector_test.wrappers:test_splunk_connection",
    order=32,
    preset="app.connector_packs.splunk.settings:PRESET",
    tools=(
        (1010, "search_logs", "app.tools.connectors.splunk:SearchSplunkLogsTool"),
        (1011, "get_saved_searches", "app.tools.connectors.splunk:GetSplunkSavedSearchesTool"),
        (1012, "get_index_stats", "app.tools.connectors.splunk:GetSplunkIndexStatsTool"),
    ),
)
