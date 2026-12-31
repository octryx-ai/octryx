"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("infrastructure", 10, {
        "list_releases": {
            "type": "function",
            "function": {
                "name": "list_releases",
                "description": "List Helm releases in an allowed namespace",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "namespace": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 11, {
        "get_status": {
            "type": "function",
            "function": {
                "name": "get_status",
                "description": "Get status details for a Helm release",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "release_name": {"type": "string"},
                        "name": {"type": "string", "description": "Alias for release_name"},
                        "namespace": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 12, {
        "get_history": {
            "type": "function",
            "function": {
                "name": "get_history",
                "description": "Get revision history for a Helm release",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "release_name": {"type": "string"},
                        "name": {"type": "string", "description": "Alias for release_name"},
                        "namespace": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 13, {
        "upgrade": {
            "type": "function",
            "function": {
                "name": "upgrade",
                "description": "Run helm upgrade --install with dry-run support and approval gating for real changes",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "release_name": {"type": "string"},
                        "name": {"type": "string", "description": "Alias for release_name"},
                        "chart": {"type": "string"},
                        "namespace": {"type": "string"},
                        "values_file": {"type": "string"},
                        "set_values": {"type": "array", "items": {"type": "string"}},
                        "dry_run": {"type": "boolean"},
                        "wait": {"type": "boolean"},
                        "timeout": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 14, {
        "rollback": {
            "type": "function",
            "function": {
                "name": "rollback",
                "description": "Rollback a Helm release revision with approval gating",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "release_name": {"type": "string"},
                        "name": {"type": "string", "description": "Alias for release_name"},
                        "namespace": {"type": "string"},
                        "revision": {"type": "string"},
                        "wait": {"type": "boolean"},
                    },
                    "required": ["revision"],
                },
            },
        },
    }),
)
