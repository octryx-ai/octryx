"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="newrelic",
    label="New Relic",
    connection_test="app.services.connector_test.wrappers:test_newrelic_connection",
    order=16,
    preset="app.connector_packs.newrelic.settings:PRESET",
    tools=(
        (1059, "nrql_query", "app.tools.connectors.newrelic:QueryNewRelicNrqlTool"),
        (1060, "get_alerts", "app.tools.connectors.newrelic:GetNewRelicAlertsTool"),
        (1061, "get_apm_data", "app.tools.connectors.newrelic:GetNewRelicApmDataTool"),
    ),
)
