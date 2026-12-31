"""Tool schemas this provider contributes to the shared definition domains, by domain."""

from __future__ import annotations

DEFINITIONS: dict[str, dict[str, dict]] = {
    "knowledge": {
        "acknowledge": {
            "type": "function",
            "function": {
                "name": "acknowledge",
                "description": "Acknowledge a PagerDuty incident or OpsGenie alert",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "incident_id": {"type": "string"},
                        "alert_id": {"type": "string", "description": "Alias for incident_id"},
                        "message": {"type": "string"},
                        "identifier_type": {"type": "string"},
                        "from_email": {"type": "string"},
                    },
                },
            },
        },
    },
}

ORDERED = (
    ("incident_management", 2, {
        "list_oncall": {
            "type": "function",
            "function": {
                "name": "list_oncall",
                "description": "List current on-call responders from PagerDuty or OpsGenie",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "schedule_id": {"type": "string"},
                        "escalation_policy_id": {"type": "string"},
                        "team_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("incident_management", 3, {
        "resolve": {
            "type": "function",
            "function": {
                "name": "resolve",
                "description": "Resolve a PagerDuty incident or OpsGenie alert",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "incident_id": {"type": "string"},
                        "alert_id": {"type": "string", "description": "Alias for incident_id"},
                        "message": {"type": "string"},
                        "identifier_type": {"type": "string"},
                        "from_email": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("incident_management", 4, {
        "get_schedule": {
            "type": "function",
            "function": {
                "name": "get_schedule",
                "description": "Get schedule metadata from PagerDuty or OpsGenie",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "schedule_id": {"type": "string"},
                        "identifier_type": {"type": "string"},
                    },
                    "required": ["schedule_id"],
                },
            },
        },
    }),
    ("connectors", 49, {
        "create_incident": {
            "type": "function",
            "function": {
                "name": "create_incident",
                "description": "Create an incident in PagerDuty, an alert in OpsGenie, or an incident in Statuspage",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {
                            "type": "string",
                            "description": "Optional explicit provider override: pagerduty, opsgenie or statuspage",
                        },
                        "title": {"type": "string"},
                        "message": {"type": "string", "description": "Alias for title"},
                        "details": {"type": "string"},
                        "description": {"type": "string", "description": "Alias for details"},
                        "page_id": {"type": "string", "description": "Statuspage page id"},
                        "status": {"type": "string", "description": "Statuspage incident status such as investigating"},
                        "component_ids": {"type": "array", "items": {"type": "string"}},
                        "component_status": {
                            "type": "string",
                            "description": "Optional Statuspage component status override",
                        },
                        "impact_override": {"type": "string", "description": "Optional Statuspage impact override"},
                        "service_id": {"type": "string", "description": "PagerDuty service id"},
                        "escalation_policy_id": {"type": "string"},
                        "assignee_ids": {"type": "array", "items": {"type": "string"}},
                        "responder_ids": {"type": "array", "items": {"type": "string"}},
                        "team_id": {"type": "string", "description": "OpsGenie team id"},
                        "priority": {"type": "string", "description": "OpsGenie priority such as P1-P5"},
                        "urgency": {"type": "string", "description": "PagerDuty urgency such as high or low"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "metadata": {"type": "object"},
                    },
                },
            },
        },
    }),
    ("connectors", 52, {
        "escalate": {
            "type": "function",
            "function": {
                "name": "escalate",
                "description": "Escalate an existing PagerDuty incident or OpsGenie alert",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "incident_id": {"type": "string"},
                        "alert_id": {"type": "string", "description": "Alias for incident_id"},
                        "message": {"type": "string"},
                        "responder_ids": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Required for PagerDuty escalation",
                        },
                        "identifier_type": {"type": "string", "description": "OpsGenie identifier type (default: id)"},
                        "from_email": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("connectors", 53, {
        "get_escalation_policy": {
            "type": "function",
            "function": {
                "name": "get_escalation_policy",
                "description": "Get escalation policy metadata from PagerDuty or OpsGenie",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "escalation_policy_id": {"type": "string"},
                        "escalation_id": {"type": "string", "description": "Alias for opsgenie escalation id"},
                        "identifier_type": {"type": "string"},
                    },
                },
            },
        },
    }),
)
