"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("observability", 1, {
        "get_project_metrics": {
            "type": "function",
            "function": {
                "name": "get_project_metrics",
                "description": "Get SonarQube project metrics for an allowed project",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_key": {"type": "string"},
                        "metrics": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["project_key"],
                },
            },
        },
    }),
    ("observability", 2, {
        "get_quality_gate": {
            "type": "function",
            "function": {
                "name": "get_quality_gate",
                "description": "Get the SonarQube quality gate status for an allowed project",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_key": {"type": "string"},
                    },
                    "required": ["project_key"],
                },
            },
        },
    }),
)
