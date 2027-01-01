"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"datadog": ("datadog_url", "datadog_api_key", "datadog_app_key", "datadog_web_url")}

OWNERS = {
    "get_apm_traces": "datadog",
    "get_events": "datadog",
    "get_service_map": "datadog",
    "list_monitors": "datadog",
    "query_metrics": "datadog",
}

SHARED_TOOLS = ("get_apm_traces", "get_events", "get_service_map", "list_monitors", "query_metrics")
