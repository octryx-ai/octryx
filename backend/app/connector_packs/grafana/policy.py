"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"grafana": ("grafana_url", "grafana_token")}

OWNERS = {
    "create_snapshot": "grafana",
    "get_dashboard_json": "grafana",
    "list_grafana_alerts": "grafana",
    "read_grafana_alert": "grafana",
    "render_panel_as_image": "grafana",
}

SHARED_TOOLS = (
    "create_snapshot",
    "get_dashboard_json",
    "list_grafana_alerts",
    "read_grafana_alert",
    "render_panel_as_image",
)

WRITES = ("create_snapshot",)

SUMMARY_TOOLS = {"observability": ("list_grafana_alerts", "read_grafana_alert")}

SATISFIES = {"observability": ("read_grafana_alert", "list_grafana_alerts")}

SUMMARY_DOMAINS = {"list_grafana_alerts": ("observability",), "read_grafana_alert": ("observability",)}

LABELS = {'grafana': 'Grafana'}

BREAKER_TERMS = (5, ('grafana',))
