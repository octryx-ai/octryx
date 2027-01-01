"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="outlook_calendar",
    label="Outlook / Exchange Calendar",
    connection_test="app.services.connector_test.wrappers:test_outlook_calendar_connection",
    order=26,
    preset="app.connector_packs.outlook_calendar.settings:PRESET",
    tools=(
        (1034, "get_free_busy", "app.tools.connectors.outlook:GetOutlookFreeBusyTool"),
        (1035, "list_meetings", "app.tools.connectors.outlook:ListOutlookMeetingsTool"),
        (1036, "create_meeting", "app.tools.connectors.outlook:CreateOutlookMeetingTool"),
        (1037, "find_next_slot", "app.tools.connectors.outlook:FindNextOutlookSlotTool"),
        (1038, "check_absence", "app.tools.connectors.outlook:CheckOutlookAbsenceTool"),
        (1039, "send_meeting_invite", "app.tools.connectors.outlook:SendOutlookMeetingInviteTool"),
    ),
)
