"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 0, {
        "get_dashboard_json": {
            "type": "function",
            "function": {
                "name": "get_dashboard_json",
                "description": "Get the full Grafana dashboard JSON by UID",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "dashboard_uid": {"type": "string"},
                    },
                    "required": ["dashboard_uid"],
                },
            },
        },
    }),
)
