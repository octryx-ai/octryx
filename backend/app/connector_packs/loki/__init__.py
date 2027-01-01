"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
    ),
    definitions=(31, "app.tool_definitions.loki:get_loki_definitions"),
    key="loki",
    label="Loki",
    order=6,
    preset="app.connector_packs.loki.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.observability:LOKI",
    descriptor_order=9,
    tools=((6, "query_loki", "app.tools.loki:QueryLoki"),),
)
