"""Provider activation and tool policy metadata."""

ALIASES = {"incident_management": ("incident", "incident-management", "incident_management", "opsgenie", "pagerduty")}

CONFIG_KEYS = {
    "incident_management": (
        "incident_management_enabled",
        "incident_provider",
        "statuspage_page_id",
        "pagerduty_service_id",
        "pagerduty_service_ids",
        "opsgenie_team_id",
        "opsgenie_team_ids",
    )
}

OWNERS = {
    "create_incident": "incident_management",
    "escalate": "incident_management",
    "get_escalation_policy": "incident_management",
    "get_schedule": "incident_management",
    "list_oncall": "incident_management",
    "acknowledge": "incident_management",
    "resolve": "incident_management",
}

WRITES = ("acknowledge", "create_incident", "escalate", "resolve")

LIST_FIELDS = {
    "opsgenie_escalation_ids": (),
    "opsgenie_schedule_ids": (),
    "opsgenie_team_ids": (),
    "pagerduty_escalation_policy_ids": (),
    "pagerduty_schedule_ids": (),
    "pagerduty_service_ids": (),
}
