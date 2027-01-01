"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("incident_management", 0, {
        "list_components": {
            "type": "function",
            "function": {
                "name": "list_components",
                "description": "List Atlassian Statuspage components for the configured page",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("incident_management", 1, {
        "update_component_status": {
            "type": "function",
            "function": {
                "name": "update_component_status",
                "description": "Update the status of an Atlassian Statuspage component",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_id": {"type": "string"},
                        "component_id": {"type": "string"},
                        "status": {"type": "string"},
                    },
                    "required": ["component_id", "status"],
                },
            },
        },
    }),
    ("connectors", 50, {
        "update_incident": {
            "type": "function",
            "function": {
                "name": "update_incident",
                "description": "Update an Atlassian Statuspage incident",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_id": {"type": "string"},
                        "incident_id": {"type": "string"},
                        "title": {"type": "string"},
                        "name": {"type": "string", "description": "Alias for title"},
                        "status": {"type": "string"},
                        "body": {"type": "string"},
                        "details": {"type": "string", "description": "Alias for body"},
                        "message": {"type": "string", "description": "Alias for body"},
                        "component_ids": {"type": "array", "items": {"type": "string"}},
                        "component_status": {"type": "string"},
                    },
                    "required": ["incident_id"],
                },
            },
        },
    }),
    ("connectors", 51, {
        "resolve_incident": {
            "type": "function",
            "function": {
                "name": "resolve_incident",
                "description": "Resolve an Atlassian Statuspage incident",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_id": {"type": "string"},
                        "incident_id": {"type": "string"},
                    },
                    "required": ["incident_id"],
                },
            },
        },
    }),
)
