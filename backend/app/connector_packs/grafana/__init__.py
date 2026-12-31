"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
    ),
    definitions=(25, "app.tool_definitions.grafana:get_grafana_definitions"),
    key="grafana",
    label="Grafana",
    order=4,
    preset="app.connector_packs.grafana.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.observability:GRAFANA",
    descriptor_order=8,
    tools=(
        (0, "read_grafana_alert", "app.tools.grafana:ReadGrafanaAlert"),
        (1, "list_grafana_alerts", "app.tools.grafana:ListGrafanaAlerts"),
        (2, "render_panel_as_image", "app.tools.grafana:RenderGrafanaPanelAsImage"),
        (3, "create_snapshot", "app.tools.grafana:CreateGrafanaSnapshot"),
        (4, "get_dashboard_json", "app.tools.grafana:GetGrafanaDashboardJson"),
    ),
)
