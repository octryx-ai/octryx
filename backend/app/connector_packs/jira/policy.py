"""Provider activation and tool policy metadata."""

ALIASES = {"jira": ("atlassian-jira", "atlassian_jira", "jira")}

CONFIG_KEYS = {"jira": ("jira_url", "jira_project_key", "jira_project_keys", "jira_projects", "jira_allowed_projects")}

OWNERS = {
    "search_jira_tickets": "jira",
    "get_jira_ticket": "jira",
    "search_jira_users": "jira",
    "list_jira_projects": "jira",
    "list_jira_issue_types": "jira",
    "list_jira_priorities": "jira",
    "list_jira_transitions": "jira",
    "transition_jira_ticket": "jira",
    "add_jira_comment": "jira",
    "create_jira_ticket": "jira",
    "update_jira_ticket": "jira",
    "list_jira_versions": "jira",
    "create_jira_version": "jira",
    "release_jira_version": "jira",
    "create_jira_release_bundle": "jira",
    "create_jira_sprint_bundle": "jira",
    "list_jira_boards": "jira",
    "list_jira_sprints": "jira",
    "create_jira_sprint": "jira",
    "get_sprint_issues": "jira",
    "add_issues_to_sprint": "jira",
    "jira_release_status": "jira",
}

WRITE_TARGETS = {
    "jira_project": ("project_key", "project"),
    "jira_issue": ("ticket_id", "ticket_ids", "issue_key", "parent_key", "epic_key", "issue_id", "issue_number"),
}

WRITES = (
    "add_issues_to_sprint",
    "add_jira_comment",
    "create_jira_release_bundle",
    "create_jira_sprint",
    "create_jira_sprint_bundle",
    "create_jira_ticket",
    "create_jira_version",
    "release_jira_version",
    "transition_jira_ticket",
    "update_jira_ticket",
)

SUMMARY_TOOLS = {"jira": ("list_jira_projects", "search_jira_tickets", "get_jira_ticket")}

SATISFIES = {"jira": ("get_jira_ticket", "list_jira_projects", "search_jira_tickets")}

SUMMARY_DOMAINS = {"list_jira_projects": ("jira",), "search_jira_tickets": ("jira",), "get_jira_ticket": ("jira",)}

LIST_FIELDS = {"jira_allowed_projects": ()}

LABELS = {'jira': 'Jira'}

DEFAULT_OBJECTS = {'jira': 'issue'}

FAMILIES = {'search_jira_tickets': 'tickets', 'get_jira_ticket': 'tickets'}

AGENT_MARKERS = {"delivery-pm": ("jira",)}
AGENT_PRIORITY = (
    (("jira sprint planner", "jira release coordinator"), 40),
    (("stable jira worker",), -10),
)
ADMIN_PRIORITY = (
    (("jira sprint planner",), 40),
    (("jira release coordinator",), 40),
    (("stable jira worker",), -8),
)

BREAKER_TERMS = (0, ('jira',))

ACCOUNT_ALIASES = ("jsm",)

ANALYSIS_TOOLS = ("search_jira_tickets", "get_jira_ticket")
DELIVERY_TOOLS = ("add_jira_comment",)
WORKER_CRITICAL = True
MONITOR_TYPES = ("jira_backlog",)

WORKSPACE_CREDENTIALS = True
WORK_INTAKE = True
CHECK_KNOWLEDGE_CONNECTION = True
CORE_CHAT = ("search_jira_tickets", "get_jira_ticket", "create_jira_ticket", "add_jira_comment")
CHAT_OMIT = {"search_jira_tickets": ("fix_version", "start_at")}
CHAT_SYSTEMS = (("jira", "Jira"),)
DEFAULT_READ = ("search_jira_tickets", "get_jira_ticket", "list_jira_projects")
MORE_CHAT_READ = ("list_jira_transitions",)
GRAPH_READ = ("jira_release_status",)
CODING_TICKETS = ("get_jira_ticket", "search_jira_tickets", "add_jira_comment")
LIMIT_PARAMS = {"search_jira_tickets": ("limit",)}
LIVE_READS = ("get_jira_ticket", "search_jira_tickets")
EVENT_TITLES = {"jira.create_issue": "Jira ticket", "jira.comment": "Jira comment", "jira.transition": "Jira status"}
MARKING = {
    "add_jira_comment": (("body",), False, None),
    "create_jira_ticket": (("description",), True, None),
    "update_jira_ticket": (("description",), False, None),
}
DIAGRAM_ICONS = {"jira": "Jira_Logo"}

SEED_BINDINGS = {
    "ticket.create": "jira.create_issue",
    "ticket.transition": "jira.transition",
    "ticket.comment": "jira.comment",
    "ticket.read": "get_jira_ticket",
    "ticket.search": "search_jira_tickets",
}
