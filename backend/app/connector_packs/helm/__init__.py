"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="helm",
    label="Helm",
    connection_test="app.services.connector_test_service:test_helm_connection",
    order=30,
    preset="app.connector_packs.helm.settings:PRESET",
    tools=(
        (1024, "list_releases", "app.tools.connectors.helm:ListHelmReleasesTool"),
        (1025, "get_status", "app.tools.connectors.helm:GetHelmStatusTool"),
        (1026, "get_history", "app.tools.connectors.helm:GetHelmHistoryTool"),
        (1027, "upgrade", "app.tools.connectors.helm:UpgradeHelmReleaseTool"),
        (1028, "rollback", "app.tools.connectors.helm:RollbackHelmReleaseTool"),
    ),
)
