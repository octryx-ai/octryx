"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="datadog",
    label="Datadog",
    connection_test="app.services.connector_test.wrappers:test_datadog_connection",
    order=15,
    preset="app.connector_packs.datadog.settings:PRESET",
    tools=(
        (1054, "query_metrics", "app.tools.connectors.datadog:QueryDatadogMetricsTool"),
        (1055, "list_monitors", "app.tools.connectors.datadog:ListDatadogMonitorsTool"),
        (1056, "get_events", "app.tools.connectors.datadog:GetDatadogEventsTool"),
        (1057, "get_apm_traces", "app.tools.connectors.datadog:GetDatadogApmTracesTool"),
        (1058, "get_service_map", "app.tools.connectors.datadog:GetDatadogServiceMapTool"),
    ),
)
