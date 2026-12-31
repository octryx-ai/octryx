"""Ordered tool schemas contributed by this provider."""

from app.connector_registry import providers

DEFINITIONS = {}

ORDERED = (
    ("integrations", 0, {
        "list_issues": {
            "type": "function",
            "function": {
                "name": "list_issues",
                "description": "List SonarQube or Linear issues",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "sonarqube or linear"},
                        "project_key": {"type": "string"},
                        "team_id": {"type": "string"},
                        "query": {"type": "string"},
                        "state_id": {"type": "string"},
                        "severities": {"type": "array", "items": {"type": "string"}},
                        "types": {"type": "array", "items": {"type": "string"}},
                        "statuses": {"type": "array", "items": {"type": "string"}},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
)

_offered = [key for key in ("linear", "sonarqube") if key in providers()]
if len(_offered) == 1:
    _function = ORDERED[0][2]["list_issues"]["function"]
    _function["description"] = f"List {providers()[_offered[0]].label} issues"
    _fields = _function["parameters"]["properties"]
    _fields["provider"] = {"type": "string", "enum": _offered}
    for _field in (("team_id", "query", "state_id") if "linear" not in _offered else
                   ("project_key", "severities", "types", "statuses")):
        _fields.pop(_field, None)
