PRESET = {
    "label": "Loki",
    "description": "Loki query endpoint.",
    "fields": ["loki_url"],
    "tools": [
        {"name": "query_loki", "description": "Query log streams via LogQL"},
    ],
    "example": {
        "loki_url": "https://loki.example.com",
    },
}
