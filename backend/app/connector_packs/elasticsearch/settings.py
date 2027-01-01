PRESET = {
    "label": "Elasticsearch",
    "description": "Elasticsearch endpoint and credentials for search, index and cluster troubleshooting.",
    "fields": [
        "elasticsearch_url",
        "elasticsearch_username",
        "elasticsearch_password",
        "elasticsearch_api_key",
        "elasticsearch_allowed_indices",
    ],
    "secret_fields": ["elasticsearch_password", "elasticsearch_api_key"],
    "tools": [
        {"name": "get_elasticsearch_cluster_health", "description": "Read Elasticsearch cluster health"},
        {"name": "search_elasticsearch_documents", "description": "Search documents in an allowed index"},
    ],
    "example": {
        "elasticsearch_url": "https://elasticsearch.example.com",
        "elasticsearch_api_key": "elastic-api-key",
        "elasticsearch_allowed_indices": ["sample-app-*", "logs-*"],
    },
}
