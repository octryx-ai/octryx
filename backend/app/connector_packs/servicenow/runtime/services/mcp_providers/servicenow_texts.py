"""Descriptions of the ServiceNow tools on the Knowledge MCP, and their place among an analysis's sources."""

from .contract import ProviderTexts

TEXTS = ProviderTexts(
    tools={
        "get_servicenow_record": "Read a ServiceNow record by sys_id from an allowed table. Read-only.",
        "list_servicenow_records": "List records of an allowed ServiceNow table (sysparm_query filter). Read-only.",
        "list_servicenow_incidents": "List ServiceNow incidents (sysparm_query filter). Read-only.",
        "list_servicenow_changes": "List ServiceNow change requests (sysparm_query filter). Read-only.",
    },
    phrases={"work_item_analysis_submit": ((
        "knowledge_read or work_item_context of this session",
        "knowledge_read, work_item_context or a ServiceNow read tool of this session",
    ),)},
)
