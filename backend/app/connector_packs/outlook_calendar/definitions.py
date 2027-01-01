"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("hr", 5, {
        "get_free_busy": {
            "type": "function",
            "function": {
                "name": "get_free_busy",
                "description": "Read Outlook or Exchange free/busy information for configured mailboxes",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mailbox": {"type": "string"},
                        "mailboxes": {"type": "array", "items": {"type": "string"}},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "interval_minutes": {"type": "integer"},
                        "time_zone": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("hr", 6, {
        "list_meetings": {
            "type": "function",
            "function": {
                "name": "list_meetings",
                "description": "List Outlook or Exchange calendar meetings for a mailbox",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mailbox": {"type": "string"},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("hr", 7, {
        "create_meeting": {
            "type": "function",
            "function": {
                "name": "create_meeting",
                "description": "Create an Outlook or Exchange meeting with approval gating",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mailbox": {"type": "string"},
                        "subject": {"type": "string"},
                        "body": {"type": "string"},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "location": {"type": "string"},
                        "attendees": {"type": "array", "items": {"type": "string"}},
                        "online_meeting": {"type": "boolean"},
                        "time_zone": {"type": "string"},
                    },
                    "required": ["subject", "start", "end"],
                },
            },
        },
    }),
    ("hr", 8, {
        "find_next_slot": {
            "type": "function",
            "function": {
                "name": "find_next_slot",
                "description": "Find the next free Outlook or Exchange calendar slot",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mailbox": {"type": "string"},
                        "mailboxes": {"type": "array", "items": {"type": "string"}},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "duration_minutes": {"type": "integer"},
                        "interval_minutes": {"type": "integer"},
                        "time_zone": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("hr", 9, {
        "check_absence": {
            "type": "function",
            "function": {
                "name": "check_absence",
                "description": "Check whether a mailbox is marked as absent or out-of-office",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mailbox": {"type": "string"},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("hr", 10, {
        "send_meeting_invite": {
            "type": "function",
            "function": {
                "name": "send_meeting_invite",
                "description": "Create and send an Outlook or Exchange meeting invite with approval gating",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mailbox": {"type": "string"},
                        "subject": {"type": "string"},
                        "body": {"type": "string"},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "location": {"type": "string"},
                        "attendees": {"type": "array", "items": {"type": "string"}},
                        "online_meeting": {"type": "boolean"},
                        "time_zone": {"type": "string"},
                    },
                    "required": ["subject", "start", "end", "attendees"],
                },
            },
        },
    }),
)
