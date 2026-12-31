"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("integrations", 7, {
        "list_servicenow_records": {
            "type": "function",
            "function": {
                "name": "list_servicenow_records",
                "description": "List records from an allowed ServiceNow table",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table": {"type": "string"},
                        "query": {"type": "string", "description": "ServiceNow sysparm_query filter"},
                        "fields": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "array", "items": {"type": "string"}},
                            ]
                        },
                        "limit": {"type": "integer"},
                        "display_value": {"type": "string"},
                    },
                    "required": ["table"],
                },
            },
        },
    }),
    ("integrations", 8, {
        "get_servicenow_record": {
            "type": "function",
            "function": {
                "name": "get_servicenow_record",
                "description": "Read a ServiceNow record by sys_id from an allowed table",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table": {"type": "string"},
                        "sys_id": {"type": "string"},
                        "fields": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "array", "items": {"type": "string"}},
                            ]
                        },
                        "display_value": {"type": "string"},
                    },
                    "required": ["table", "sys_id"],
                },
            },
        },
    }),
    ("integrations", 9, {
        "list_servicenow_changes": {
            "type": "function",
            "function": {
                "name": "list_servicenow_changes",
                "description": "List ServiceNow change requests",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "ServiceNow sysparm_query filter"},
                        "fields": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "array", "items": {"type": "string"}},
                            ]
                        },
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 0, {
        "list_servicenow_incidents": {
            "type": "function",
            "function": {
                "name": "list_servicenow_incidents",
                "description": "List ServiceNow incidents",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "ServiceNow sysparm_query filter"},
                        "fields": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "array", "items": {"type": "string"}},
                            ]
                        },
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
