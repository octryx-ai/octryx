"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"linear": ("linear_url", "linear_api_key", "linear_team_id", "linear_allowed_teams")}

OWNERS = {"create_issue": "linear", "update_issue": "linear"}

SHARED_TOOLS = ("create_issue", "update_issue")

WRITES = ("create_issue", "update_issue")

LABELS = {'linear': 'Linear'}
