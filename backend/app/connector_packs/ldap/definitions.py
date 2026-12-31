"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("hr", 0, {
        "search_user": {
            "type": "function",
            "function": {
                "name": "search_user",
                "description": "Search users in LDAP or Active Directory by username, email or display name",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "username": {"type": "string"},
                        "email": {"type": "string"},
                        "limit": {"type": "integer"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("hr", 1, {
        "get_groups": {
            "type": "function",
            "function": {
                "name": "get_groups",
                "description": "List LDAP groups or the groups of a specific user",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "username": {"type": "string"},
                        "user_dn": {"type": "string"},
                        "limit": {"type": "integer"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("hr", 2, {
        "check_membership": {
            "type": "function",
            "function": {
                "name": "check_membership",
                "description": "Check whether an LDAP user belongs to a specific group",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "username": {"type": "string"},
                        "group_name": {"type": "string"},
                        "group_dn": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                    "required": ["username"],
                },
            },
        },
    }),
    ("hr", 3, {
        "sync_users": {
            "type": "function",
            "function": {
                "name": "sync_users",
                "description": "Sync LDAP users and optionally provision them into the local Octryx user store",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "persist_local_users": {"type": "boolean"},
                        "roles": {"type": "array", "items": {"type": "string"}},
                        "limit": {"type": "integer"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("hr", 4, {
        "user_provisioning": {
            "type": "function",
            "function": {
                "name": "user_provisioning",
                "description": "Provision or update a local Octryx user from LDAP data for onboarding workflows",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "username": {"type": "string"},
                        "email": {"type": "string"},
                        "query": {"type": "string"},
                        "roles": {"type": "array", "items": {"type": "string"}},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
