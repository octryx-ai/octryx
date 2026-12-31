"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "elasticsearch": (
        "elasticsearch_url",
        "elasticsearch_username",
        "elasticsearch_password",
        "elasticsearch_api_key",
        "elasticsearch_allowed_indices",
    )
}

OWNERS = {"get_elasticsearch_cluster_health": "elasticsearch", "search_elasticsearch_documents": "elasticsearch"}

SHARED_TOOLS = ("get_elasticsearch_cluster_health", "search_elasticsearch_documents")

LIST_FIELDS = {"elasticsearch_allowed_indices": ()}

BREAKER_TERMS = (9, ('elasticsearch',))
