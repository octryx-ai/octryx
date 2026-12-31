"""Workflow issue binding for a confirmed start."""

import re

from app.services.workflow_routing import phased_start_jira as adapter

SOURCE = adapter.JIRA_SOURCE
LABEL = "Jira"
PROJECT = re.compile(r"\bJira[- ]?(?:Projekt|project)\s+[„\"']?([A-Z][A-Z0-9]+)\b", re.IGNORECASE)


async def read(db, *, session, key):
    return await adapter.read_jira_issue(db, session=session, key=key)


async def scope(db, **kwargs):
    return await adapter.jira_scope(db, **kwargs)


async def create(db, *, ticket, **kwargs):
    return await adapter.create_jira_issue(db, jira=ticket, **kwargs)


async def link(db, *, ticket, **kwargs):
    return await adapter.jira_work_item(db, jira=ticket, **kwargs)
