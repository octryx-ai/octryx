"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("integrations", 1, {
        "create_issue": {
            "type": "function",
            "function": {
                "name": "create_issue",
                "description": "Create a Linear issue",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "team_id": {"type": "string"},
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "priority": {"type": "number"},
                        "state_id": {"type": "string"},
                        "label_ids": {"type": "array", "items": {"type": "string"}},
                        "assignee_id": {"type": "string"},
                    },
                    "required": ["title"],
                },
            },
        },
    }),
    ("integrations", 2, {
        "update_issue": {
            "type": "function",
            "function": {
                "name": "update_issue",
                "description": "Update a Linear issue",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "issue_id": {"type": "string"},
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "priority": {"type": "number"},
                        "state_id": {"type": "string"},
                        "label_ids": {"type": "array", "items": {"type": "string"}},
                        "assignee_id": {"type": "string"},
                    },
                    "required": ["issue_id"],
                },
            },
        },
    }),
)
