"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 6, {
        "query_metrics": {
            "type": "function",
            "function": {
                "name": "query_metrics",
                "description": "Query Datadog metrics for a time range",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "from": {"type": "integer"},
                        "to": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            },
        },
    }),
    ("observability", 7, {
        "list_monitors": {
            "type": "function",
            "function": {
                "name": "list_monitors",
                "description": "List Datadog monitors",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("observability", 8, {
        "get_events": {
            "type": "function",
            "function": {
                "name": "get_events",
                "description": "Get Datadog events for a time range",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "start": {"type": "integer"},
                        "end": {"type": "integer"},
                        "priority": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("observability", 9, {
        "get_apm_traces": {
            "type": "function",
            "function": {
                "name": "get_apm_traces",
                "description": "Search Datadog APM traces",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "service": {"type": "string"},
                        "from": {"type": "string"},
                        "to": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("observability", 10, {
        "get_service_map": {
            "type": "function",
            "function": {
                "name": "get_service_map",
                "description": "Get Datadog service dependencies",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "env": {"type": "string"},
                    },
                },
            },
        },
    }),
)
