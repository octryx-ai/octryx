"""Provider activation and tool policy metadata."""

ALIASES = {"outlook": ("outlook", "outlook-calendar", "outlook_calendar")}

CONFIG_KEYS = {
    "outlook": (
        "outlook_tenant_id",
        "outlook_client_id",
        "outlook_client_secret",
        "outlook_access_token",
        "outlook_graph_url",
        "outlook_default_mailbox",
        "outlook_allowed_mailboxes",
        "outlook_absence_mailboxes",
        "outlook_time_zone",
    )
}

OWNERS = {
    "check_absence": "outlook",
    "create_meeting": "outlook",
    "find_next_slot": "outlook",
    "get_free_busy": "outlook",
    "list_meetings": "outlook",
    "send_meeting_invite": "outlook",
}

SHARED_TOOLS = (
    "check_absence",
    "create_meeting",
    "find_next_slot",
    "get_free_busy",
    "list_meetings",
    "send_meeting_invite",
)

WRITES = ("create_meeting", "send_meeting_invite")

LIST_FIELDS = {"outlook_absence_mailboxes": (), "outlook_allowed_mailboxes": ()}

LABELS = {'outlook': 'Outlook'}
