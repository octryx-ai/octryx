"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="elasticsearch",
    label="Elasticsearch",
    order=19,
    preset="app.connector_packs.elasticsearch.settings:PRESET",
    tools=(
        (
            1129,
            "get_elasticsearch_cluster_health",
            "app.tools.connectors.elasticsearch:GetElasticsearchClusterHealthTool",
        ),
        (1130, "search_elasticsearch_documents", "app.tools.connectors.elasticsearch:SearchElasticsearchDocumentsTool"),
    ),
)
