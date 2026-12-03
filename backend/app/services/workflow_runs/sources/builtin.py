"""The sources that ship with the platform. Jira and Octryx are the team's own work; a service desk's and
ServiceNow's records carry text customers wrote, so they are external."""

from __future__ import annotations

from .contract import register_source, register_source_family
from .jira import jira_admits, jira_items, jira_settings, jsm_items
from .octryx import octryx_items
from .servicenow import servicenow_items, servicenow_settings
from .trigger import LISTS, TITLE, TRIGGER_SOURCE, trigger_items


def register_builtin_sources() -> None:
    from . import plugin

    register_source_family(plugin.PREFIX, plugin.source_of)
    register_source("jira", jira_items, title="Jira", settings=jira_settings, admits=jira_admits,
                    lists="the team's Jira issues: what changed, status, who works on what, issue type")
    register_source("jsm", jsm_items, external=True, title="Jira Service Management", settings=jira_settings,
                    admits=jira_admits,
                    lists="requests customers raised at the service desk: status, assignee, customer")
    register_source("octryx", octryx_items, title="Octryx: runs, Work items, Epics, checks, handovers",
                    lists="this Workspace's workflow runs that finished, failed or wait, Work items that changed, "
                          "Epic progress, pull requests whose build failed, handovers nobody took")
    register_source("servicenow", servicenow_items, external=True, title="ServiceNow", settings=servicenow_settings,
                    lists="ServiceNow records of the connected table (incidents by default): state, assignee, caller")
    register_source(TRIGGER_SOURCE, trigger_items, title=TITLE, lists=LISTS, query_fields=frozenset({"limit"}))


__all__ = ["register_builtin_sources"]
