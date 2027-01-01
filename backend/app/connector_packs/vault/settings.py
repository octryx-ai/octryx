PRESET = {
    "label": "Vault",
    "description": (
        'HashiCorp Vault API access for secret reads, policy-scoped listings, lease renewal and '
        'token revocation.'
    ),
    "fields": [
        "vault_url",
        "vault_token",
        "vault_namespace",
        "vault_kv_mount",
        "vault_allowed_paths",
        "vault_audit_path",
    ],
    "secret_fields": ["vault_token"],
    "tools": [
        {"name": "read_secret", "description": "Read a HashiCorp Vault secret"},
        {"name": "list_secrets", "description": "List HashiCorp Vault secret keys"},
        {"name": "renew_lease", "description": "Renew a HashiCorp Vault lease"},
        {"name": "revoke_token", "description": "Revoke a HashiCorp Vault token"},
        {"name": "audit_log_read", "description": "Read HashiCorp Vault audit information"},
    ],
    "example": {
        "vault_url": "https://vault.example.com",
        "vault_token": "vault-token",
        "vault_namespace": "platform",
        "vault_kv_mount": "secret",
        "vault_allowed_paths": ["apps/sample-app", "shared/platform"],
        "vault_audit_path": "sys/audit",
    },
}
