"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("incident_management", 5, {
        "list_apps": {
            "type": "function",
            "function": {
                "name": "list_apps",
                "description": "List ArgoCD applications visible to the configured connector",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("incident_management", 6, {
        "get_app_status": {
            "type": "function",
            "function": {
                "name": "get_app_status",
                "description": "Get sync and health status of a single ArgoCD application",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string"},
                        "application": {"type": "string", "description": "Alias for app_name"},
                    },
                },
            },
        },
    }),
    ("incident_management", 7, {
        "sync_app": {
            "type": "function",
            "function": {
                "name": "sync_app",
                "description": "Trigger a sync of a single ArgoCD application",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string"},
                        "application": {"type": "string"},
                        "revision": {"type": "string"},
                        "prune": {"type": "boolean"},
                        "dry_run": {"type": "boolean"},
                    },
                },
            },
        },
    }),
    ("incident_management", 8, {
        "get_rollout_status": {
            "type": "function",
            "function": {
                "name": "get_rollout_status",
                "description": "Inspect rollout and operation state of a single ArgoCD application",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string"},
                        "application": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("incident_management", 9, {
        "rollback_app": {
            "type": "function",
            "function": {
                "name": "rollback_app",
                "description": "Rollback an ArgoCD application to a previous history id",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string"},
                        "application": {"type": "string"},
                        "history_id": {"type": "integer"},
                        "prune": {"type": "boolean"},
                    },
                },
            },
        },
    }),
    ("incident_management", 10, {
        "list_events": {
            "type": "function",
            "function": {
                "name": "list_events",
                "description": "List recent events of a single ArgoCD application",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string"},
                        "application": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
