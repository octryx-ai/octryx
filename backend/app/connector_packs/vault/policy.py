"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "vault": (
        "vault_url",
        "vault_token",
        "vault_namespace",
        "vault_kv_mount",
        "vault_allowed_paths",
        "vault_audit_path",
    )
}

OWNERS = {
    "audit_log_read": "vault",
    "list_secrets": "vault",
    "read_secret": "vault",
    "renew_lease": "vault",
    "revoke_token": "vault",
}

SHARED_TOOLS = ("audit_log_read", "list_secrets", "read_secret", "renew_lease", "revoke_token")

WRITES = ("renew_lease", "revoke_token")

LIST_FIELDS = {"vault_allowed_paths": ()}

LABELS = {'vault': 'Vault'}
