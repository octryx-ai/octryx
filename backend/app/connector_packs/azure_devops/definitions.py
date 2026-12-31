"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("cicd", 8, {
        "list_work_items": {
            "type": "function",
            "function": {
                "name": "list_work_items",
                "description": "List Azure DevOps work items for an allowed project",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project": {"type": "string"},
                        "work_item_type": {"type": "string"},
                        "state": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("cicd", 10, {
        "list_pipelines": {
            "type": "function",
            "function": {
                "name": "list_pipelines",
                "description": "List Azure DevOps pipelines for an allowed project",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
