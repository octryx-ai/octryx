"""Descriptions of the Jira tools on the Knowledge MCP, and what the work item tools say about Jira."""

from .contract import ProviderTexts

TEXTS = ProviderTexts(
    tools={
        "search_jira_tickets": (
            "Search the Workspace's Jira tickets by free text, issue key or JQL, restricted to its allowed "
            "projects. Do not invent project_key values. Read-only."
        ),
        "get_jira_ticket": "Read one Jira ticket with its status, description and comments. Read-only.",
    },
    built_in=("jira_release_status",),
    phrases={
        "work_item_find": (("by source key", "by Jira source key"),),
        "work_item_create": (
            ("never synced to any tracker", "never synced to Jira or any tracker"),
            ("Use for agent working tasks.", "Use for agent working tasks - Jira stays the human task list."),
        ),
        "work_item_transition": (("mapped tracker transitions", "mapped Jira transitions"),),
    },
)
