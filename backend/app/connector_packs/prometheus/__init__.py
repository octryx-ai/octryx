"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
    ),
    definitions=(35, "app.tool_definitions.prometheus:get_prometheus_definitions"),
    key="prometheus",
    label="Prometheus",
    order=5,
    preset="app.connector_packs.prometheus.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.observability:PROMETHEUS",
    descriptor_order=10,
    tools=((5, "query_prometheus", "app.tools.prometheus:QueryPrometheus"),),
)
