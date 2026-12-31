"""Extract structured records from this provider's captured revisions."""

import re

from app.services.knowledge.structured.facts import Extraction, clip
from app.services.knowledge.structured.ops_records import (
    RECORD_HEADING,
    Cite,
    link_ticket_mentions,
    record_facts,
    record_timestamp,
)
from app.services.knowledge.structured.profile_types import StructuredProfile
from app.services.knowledge.structured.tickets import ticket_key

NODE_JIRA = "JiraIssue"
TICKET_TYPES = (NODE_JIRA,)
_PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9]{1,30}$")
_JIRA_KEY = re.compile(r"^[A-Z][A-Z0-9]{1,30}-[0-9]{1,7}$")
_JIRA_FIELDS = {"Type": "type", "Status": "status", "Priority": "priority", "Resolution": "resolution"}


issue_pattern = re.compile(r"(?<![\w-])[A-Za-z][A-Za-z0-9_]{1,30}-[1-9][0-9]{0,11}(?![\w-])", re.I | re.ASCII)


def matches_issue(key: str, url: str) -> bool:
    return url.upper().endswith("/BROWSE/" + key)


def scope_projects(scopes) -> set[str]:
    keys = set()
    for scope in scopes:
        values = scope.get("project_keys") if isinstance(scope, dict) else None
        if isinstance(values, (list, tuple)):
            keys.update(key for key in values if isinstance(key, str) and _PROJECT_KEY.fullmatch(key))
    return keys


def scoped_patterns(scopes):
    keys = scope_projects(scopes)
    if not keys:
        return ()
    ordered = sorted(keys, key=lambda key: (-len(key), key))
    pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, ordered)) + r")-[1-9][0-9]{0,6}\b")
    return ((NODE_JIRA, pattern),)


def _listed(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def extract(text: str, cite: Cite, profile: StructuredProfile, patterns) -> Extraction:
    extraction = Extraction()
    heading = RECORD_HEADING.match(text)
    if heading is None or not _JIRA_KEY.fullmatch(heading.group("number")):
        extraction.warn("record_shape_unknown")
        return extraction
    key, title = heading.group("number"), heading.group("title").strip()
    project = key.rsplit("-", 1)[0]
    facts = record_facts(text)
    props = {"number": key, "title": clip(title, 200), "stub": False}
    props.update({name: facts[label][0] for label, name in _JIRA_FIELDS.items() if label in facts})
    if "Labels" in facts:
        props["labels"] = _listed(facts["Labels"][0])
    if "Created" in facts:
        props["created_at"] = record_timestamp(facts["Created"][0])
    issue = extraction.node(NODE_JIRA, ticket_key(NODE_JIRA, key), f"{key} {clip(title, 80)}",
                            cite(heading.start("number")), **props)
    for label, edge, target_type, prefix in (
        ("Components", "in_component", "JiraComponent", "jira-component"),
        ("Fix versions", "released_in", "Version", "jira-version"),
        ("Affects versions", "affects_version", "Version", "jira-version"),
    ):
        if label not in facts:
            continue
        value, offset = facts[label]
        for name in _listed(value):
            target = extraction.node(target_type, f"{prefix}:{project}/{name}", name, cite(offset),
                                     name=name, project=project)
            extraction.edge(edge, issue, target, cite(offset))
    link_ticket_mentions(extraction, issue, text, key, cite, profile, patterns)
    return extraction
