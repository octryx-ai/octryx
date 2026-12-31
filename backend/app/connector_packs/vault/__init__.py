"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="vault",
    label="Vault",
    connection_test="app.services.connector_test.wrappers:test_vault_connection",
    order=12,
    preset="app.connector_packs.vault.settings:PRESET",
    tools=(
        (1071, "read_secret", "app.tools.connectors.vault:ReadVaultSecretTool"),
        (1072, "list_secrets", "app.tools.connectors.vault:ListVaultSecretsTool"),
        (1073, "renew_lease", "app.tools.connectors.vault:RenewVaultLeaseTool"),
        (1074, "revoke_token", "app.tools.connectors.vault:RevokeVaultTokenTool"),
        (1075, "audit_log_read", "app.tools.connectors.vault:VaultAuditLogReadTool"),
    ),
)
