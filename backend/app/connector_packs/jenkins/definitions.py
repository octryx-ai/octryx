"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("cicd", 9, {
        "list_jenkins_builds": {
            "type": "function",
            "function": {
                "name": "list_jenkins_builds",
                "description": (
                    "List the recent builds of the alert target's Jenkins job in the alert window (read-only): "
                    "number, status, timestamp, commit, url, optional test summary."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "job": {
                            "type": "string",
                            "description": "One of the alert target's Jenkins jobs (default: the only one)",
                        },
                        "since": {
                            "type": "string",
                            "description": "RFC3339 time or a duration like 6h (default: the alert window)",
                        },
                        "until": {"type": "string", "description": "RFC3339 end (default: now)"},
                        "limit": {"type": "integer", "description": "At most 20 (default 10)"},
                        "include_tests": {"type": "boolean", "description": "Add each build's test counts"},
                    },
                    "required": [],
                },
            },
        },
    }),
)
