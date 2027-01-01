"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="statuspage",
    label="Statuspage.io",
    connection_test="app.services.connector_test.wrappers:test_statuspage_connection",
    order=29,
    preset="app.connector_packs.statuspage.settings:PRESET",
    tools=(
        (1020, "update_incident", "app.tools.connectors.statuspage:UpdateIncidentTool"),
        (1021, "resolve_incident", "app.tools.connectors.statuspage:ResolveStatuspageIncidentTool"),
        (1022, "list_components", "app.tools.connectors.statuspage:ListStatuspageComponentsTool"),
        (1023, "update_component_status", "app.tools.connectors.statuspage:UpdateStatuspageComponentStatusTool"),
    ),
)
