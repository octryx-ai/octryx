PRESET = {
    "label": "Outlook / Exchange Calendar",
    "description": (
        'Microsoft Graph-backed Outlook or Exchange calendar access for free/busy, meetings and '
        'absence workflows.'
    ),
    "fields": [
        "outlook_tenant_id",
        "outlook_client_id",
        "outlook_client_secret",
        "outlook_access_token",
        "outlook_graph_url",
        "outlook_default_mailbox",
        "outlook_allowed_mailboxes",
        "outlook_absence_mailboxes",
        "outlook_time_zone",
    ],
    "secret_fields": ["outlook_client_secret", "outlook_access_token"],
    "tools": [
        {"name": "get_free_busy", "description": "Read free/busy information for one or more mailboxes"},
        {"name": "list_meetings", "description": "List calendar meetings in a time window"},
        {"name": "create_meeting", "description": "Create a new calendar meeting"},
        {"name": "find_next_slot", "description": "Find the next free slot across mailboxes"},
        {"name": "check_absence", "description": "Check out-of-office or absence entries"},
        {"name": "send_meeting_invite", "description": "Create and send a meeting invite"},
    ],
    "example": {
        "outlook_tenant_id": "tenant-id",
        "outlook_client_id": "client-id",
        "outlook_client_secret": "client-secret",
        "outlook_graph_url": "https://graph.microsoft.com/v1.0",
        "outlook_default_mailbox": "alice@example.com",
        "outlook_allowed_mailboxes": ["alice@example.com", "team-calendar@example.com"],
        "outlook_absence_mailboxes": ["alice@example.com"],
        "outlook_time_zone": "UTC",
    },
}
