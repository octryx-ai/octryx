"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
    ),
    key="gcp",
    label="GCP",
    connection_test="app.services.connector_test.wrappers:test_gcp_connection",
    session_test=True,
    order=22,
    preset="app.connector_packs.gcp.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.cloud:GCP",
    descriptor_order=12,
    tools=(
        (1173, "list_gcp_projects", "app.tools.connectors.gcp:ListGcpProjectsTool"),
        (1174, "list_gcp_gke_clusters", "app.tools.connectors.gcp:ListGcpGkeClustersTool"),
        (1175, "list_gcp_compute_instances", "app.tools.connectors.gcp:ListGcpComputeInstancesTool"),
        (1176, "get_gcp_compute_logs", "app.tools.connectors.gcp:GetGcpComputeLogsTool"),
        (1177, "list_gcp_cloud_sql_instances", "app.tools.connectors.gcp:ListGcpCloudSqlInstancesTool"),
        (1178, "get_gcp_cloud_sql_metrics", "app.tools.connectors.gcp:GetGcpCloudSqlMetricsTool"),
        (1179, "list_gcp_cloud_run_services", "app.tools.connectors.gcp:ListGcpCloudRunServicesTool"),
        (1180, "get_gcp_cloud_run_logs", "app.tools.connectors.gcp:GetGcpCloudRunLogsTool"),
    ),
)
