"""Provider activation and tool policy metadata."""

ALIASES = {"statuspage": ("statuspage", "statuspage-io", "statuspage_io")}

CONFIG_KEYS = {
    "statuspage": (
        "statuspage_url",
        "statuspage_api_key",
        "statuspage_page_id",
        "statuspage_allowed_page_ids",
        "statuspage_allowed_component_ids",
        "statuspage_web_url",
    )
}

OWNERS = {
    "update_incident": "incident_management",
    "resolve_incident": "incident_management",
    "list_components": "statuspage",
    "update_component_status": "statuspage",
}

SHARED_TOOLS = ("list_components", "update_component_status")

WRITES = ("resolve_incident", "update_component_status", "update_incident")

LABELS = {'statuspage': 'Statuspage'}
