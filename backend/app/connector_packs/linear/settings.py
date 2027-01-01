PRESET = {
    "label": "Linear",
    "description": "Linear issue management via GraphQL for issue discovery and change operations.",
    "fields": [
        "linear_url",
        "linear_api_key",
        "linear_team_id",
        "linear_allowed_teams",
    ],
    "secret_fields": ["linear_api_key"],
    "tools": [
        {"name": "list_issues", "description": "List Linear issues"},
        {"name": "create_issue", "description": "Create a Linear issue"},
        {"name": "update_issue", "description": "Update a Linear issue"},
    ],
    "example": {
        "linear_url": "https://api.linear.app/graphql",
        "linear_api_key": "linear-api-key",
        "linear_team_id": "team-sample",
        "linear_allowed_teams": ["team-sample"],
    },
}
