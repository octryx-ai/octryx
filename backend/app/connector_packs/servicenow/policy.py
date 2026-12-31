"""Provider activation and tool policy metadata."""

ALIASES = {"servicenow": ("service-now", "service_now", "servicenow")}

CONFIG_KEYS = {"servicenow": ("servicenow_url", "servicenow_instance_url", "servicenow_enabled")}

OWNERS = {
    "list_servicenow_incidents": "servicenow",
    "get_servicenow_record": "servicenow",
    "list_servicenow_changes": "servicenow",
    "list_servicenow_records": "servicenow",
}

SHARED_TOOLS = ("get_servicenow_record", "list_servicenow_changes", "list_servicenow_records")

LIST_FIELDS = {"servicenow_allowed_tables": ()}

LABELS = {'servicenow': 'ServiceNow'}

DEFAULT_OBJECTS = {'servicenow': 'record'}

FAMILIES = {
    "list_servicenow_incidents": "tickets",
    "get_servicenow_record": "tickets",
    "list_servicenow_changes": "tickets",
}

CLIENT_ID_FIELDS = ("servicenow_client_id", "servicenow_username")

BREAKER_TERMS = (8, ('servicenow',))

ANALYSIS_TOOLS = ("list_servicenow_incidents", "get_servicenow_record")

WORK_INTAKE = True
CHECK_KNOWLEDGE_CONNECTION = True
CHAT_SYSTEMS = (("servicenow", "ServiceNow"),)
SKILL_TAGS = (("servicenow", "ServiceNow"),)
SEAT_ANALYSIS_TOOLS = (
    "list_servicenow_incidents", "list_servicenow_changes", "list_servicenow_records", "get_servicenow_record",
)
LIVE_READS = (
    "get_servicenow_record",
    "list_servicenow_records",
    "list_servicenow_incidents",
    "list_servicenow_changes",
)
EXTRA_READ_FAMILIES = (("servicenow_read", LIVE_READS),)

SEED_BINDINGS = {
    "desk.incidents": "list_servicenow_incidents",
    "desk.record": "get_servicenow_record",
    "desk.changes": "list_servicenow_changes",
}
