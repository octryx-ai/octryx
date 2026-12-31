PRESET = {
    "label": "Datadog",
    "description": (
        'Datadog observability and APM access for metrics, monitors, events, traces and service '
        'dependencies.'
    ),
    "fields": ["datadog_url", "datadog_api_key", "datadog_app_key", "datadog_web_url"],
    "secret_fields": ["datadog_api_key", "datadog_app_key"],
    "tools": [
        {"name": "query_metrics", "description": "Query Datadog metrics"},
        {"name": "list_monitors", "description": "List Datadog monitors"},
        {"name": "get_events", "description": "Get Datadog events"},
        {"name": "get_apm_traces", "description": "Search Datadog APM traces"},
        {"name": "get_service_map", "description": "Get Datadog service dependencies"},
    ],
    "example": {
        "datadog_url": "https://api.datadoghq.com",
        "datadog_api_key": "dd-api-key",
        "datadog_app_key": "dd-app-key",
        # Where monitors and events open for a person (the account's site); optional, enables source links.
        "datadog_web_url": "https://app.datadoghq.com",
    },
}
