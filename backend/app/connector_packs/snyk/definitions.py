"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 3, {
        "list_vulnerabilities": {
            "type": "function",
            "function": {
                "name": "list_vulnerabilities",
                "description": "List Snyk vulnerabilities for an allowed project",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["project_id"],
                },
            },
        },
    }),
    ("observability", 4, {
        "get_severity": {
            "type": "function",
            "function": {
                "name": "get_severity",
                "description": "Get severity details for a Snyk issue",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "issue_id": {"type": "string"},
                    },
                    "required": ["project_id", "issue_id"],
                },
            },
        },
    }),
    ("observability", 5, {
        "get_fix_advice": {
            "type": "function",
            "function": {
                "name": "get_fix_advice",
                "description": "Get fix advice for a Snyk issue",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "issue_id": {"type": "string"},
                    },
                    "required": ["project_id", "issue_id"],
                },
            },
        },
    }),
)
