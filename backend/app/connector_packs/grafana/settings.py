PRESET = {
    "label": "Grafana",
    "description": "Grafana alerting and dashboard rendering access.",
    "fields": ["grafana_url", "grafana_token"],
    "secret_fields": ["grafana_token"],
    "tools": [
        {"name": "read_grafana_alert", "description": "Get details of a specific alert"},
        {"name": "list_grafana_alerts", "description": "List all active alerts"},
        {"name": "render_panel_as_image", "description": "Render a Grafana panel as an image"},
        {"name": "create_snapshot", "description": "Create a Grafana snapshot"},
        {"name": "get_dashboard_json", "description": "Get Grafana dashboard JSON"},
    ],
    "example": {
        "grafana_url": "https://grafana.example.com",
        "grafana_token": "grafana-service-token",
    },
}
