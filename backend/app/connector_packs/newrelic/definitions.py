"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 11, {
        "nrql_query": {
            "type": "function",
            "function": {
                "name": "nrql_query",
                "description": "Run a New Relic NRQL query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "account_id": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            },
        },
    }),
    ("observability", 12, {
        "get_alerts": {
            "type": "function",
            "function": {
                "name": "get_alerts",
                "description": "Get alerts from New Relic or Splunk",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "Optional override: newrelic or splunk"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("observability", 13, {
        "get_apm_data": {
            "type": "function",
            "function": {
                "name": "get_apm_data",
                "description": "Get New Relic APM application data",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "account_id": {"type": "integer"},
                        "entity_name": {"type": "string"},
                        "service_name": {"type": "string"},
                    },
                },
            },
        },
    }),
)
