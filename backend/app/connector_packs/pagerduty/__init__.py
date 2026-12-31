"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="pagerduty",
    label="PagerDuty / OpsGenie",
    connection_test="app.services.connector_test.wrappers:test_pagerduty_connection",
    order=28,
    preset="app.connector_packs.pagerduty.settings:PRESET",
    tools=(
        (1013, "create_incident", "app.tools.connectors.incidents:CreateIncidentTool"),
        (1014, "escalate", "app.tools.connectors.incidents:EscalateTool"),
        (1015, "list_oncall", "app.tools.connectors.incidents:ListOnCallTool"),
        (1016, "acknowledge", "app.tools.connectors.incidents:AcknowledgeTool"),
        (1017, "resolve", "app.tools.connectors.incidents:ResolveTool"),
        (1018, "get_schedule", "app.tools.connectors.incidents:GetScheduleTool"),
        (1019, "get_escalation_policy", "app.tools.connectors.incidents:GetEscalationPolicyTool"),
    ),
)
