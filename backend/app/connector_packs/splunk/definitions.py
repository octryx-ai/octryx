"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 16, {
        "search_logs": {
            "type": "function",
            "function": {
                "name": "search_logs",
                "description": "Run a Splunk SPL search and return structured results",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "search": {"type": "string", "description": "Alias for query"},
                        "earliest_time": {"type": "string"},
                        "latest_time": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("observability", 17, {
        "get_saved_searches": {
            "type": "function",
            "function": {
                "name": "get_saved_searches",
                "description": "List Splunk saved searches",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("observability", 18, {
        "get_index_stats": {
            "type": "function",
            "function": {
                "name": "get_index_stats",
                "description": "Return index-level event counts from Splunk",
                "parameters": {
                    "type": "object",
                    "properties": {},
                },
            },
        },
    }),
)
