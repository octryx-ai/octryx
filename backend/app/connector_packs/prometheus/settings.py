PRESET = {
    "label": "Prometheus",
    "description": "Prometheus query endpoint.",
    "fields": ["prometheus_url"],
    "tools": [
        {"name": "query_prometheus", "description": "Execute a PromQL query"},
    ],
    "example": {
        "prometheus_url": "https://prometheus.example.com",
    },
}
