"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("infrastructure", 0, {
        "read_secret": {
            "type": "function",
            "function": {
                "name": "read_secret",
                "description": "Read a secret from HashiCorp Vault for an allowed path",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "version": {"type": "integer"},
                    },
                    "required": ["path"],
                },
            },
        },
    }),
    ("infrastructure", 1, {
        "list_secrets": {
            "type": "function",
            "function": {
                "name": "list_secrets",
                "description": "List secret keys from HashiCorp Vault for an allowed path",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["path"],
                },
            },
        },
    }),
    ("infrastructure", 2, {
        "renew_lease": {
            "type": "function",
            "function": {
                "name": "renew_lease",
                "description": "Renew a HashiCorp Vault lease",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lease_id": {"type": "string"},
                        "increment_seconds": {"type": "integer"},
                    },
                    "required": ["lease_id"],
                },
            },
        },
    }),
    ("infrastructure", 3, {
        "revoke_token": {
            "type": "function",
            "function": {
                "name": "revoke_token",
                "description": "Revoke a HashiCorp Vault token or revoke the current token",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "token": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 4, {
        "audit_log_read": {
            "type": "function",
            "function": {
                "name": "audit_log_read",
                "description": "Read HashiCorp Vault audit information from the configured endpoint",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
