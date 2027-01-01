"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 14, {
        "get_elasticsearch_cluster_health": {
            "type": "function",
            "function": {
                "name": "get_elasticsearch_cluster_health",
                "description": "Read Elasticsearch cluster health",
                "parameters": {"type": "object", "properties": {}},
            },
        },
    }),
    ("observability", 15, {
        "search_elasticsearch_documents": {
            "type": "function",
            "function": {
                "name": "search_elasticsearch_documents",
                "description": "Search documents in an allowed Elasticsearch index",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "string"},
                        "query": {"type": "string", "description": "Lucene/query_string query"},
                        "query_body": {"type": "object", "description": "Full Elasticsearch query DSL body"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["index"],
                },
            },
        },
    }),
)
