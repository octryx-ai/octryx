"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="argocd",
    label="ArgoCD",
    connection_test="app.services.connector_test.wrappers:test_argocd_connection",
    order=23,
    preset="app.connector_packs.argocd.settings:PRESET",
    tools=(
        (1076, "list_apps", "app.tools.connectors.argocd:ListArgoCdAppsTool"),
        (1077, "get_app_status", "app.tools.connectors.argocd:GetArgoCdAppStatusTool"),
        (1078, "sync_app", "app.tools.connectors.argocd:SyncArgoCdAppTool"),
        (1079, "get_rollout_status", "app.tools.connectors.argocd:GetArgoCdRolloutStatusTool"),
        (1080, "rollback_app", "app.tools.connectors.argocd:RollbackArgoCdAppTool"),
        (1081, "list_events", "app.tools.connectors.argocd:ListArgoCdEventsTool"),
    ),
)
