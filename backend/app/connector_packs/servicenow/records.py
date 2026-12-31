"""Extract structured records from this provider's captured revisions."""
import re
from urllib.parse import unquote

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

TICKET_TYPES = ("Incident", "Change", "Problem")
PROFILE_TICKETS = True
_SN_FIELDS = {"State": "state", "Problem state": "problem_state", "Priority": "priority", "Impact": "impact",
              "Urgency": "urgency", "Category": "category", "Subcategory": "subcategory", "Close code": "close_code",
              "Known error": "known_error"}
_SN_TIMES = {"Opened": "opened_at", "Resolved": "resolved_at", "Closed": "closed_at"}


issue_pattern = re.compile(r"(?<![\w-])(?:INC|CHG)[0-9]{7,12}(?![\w-])", re.I | re.ASCII)


def matches_issue(key: str, url: str) -> bool:
    table = "incident" if key.startswith("INC") else "change_request"
    return re.fullmatch(
        rf"https://[^/?#@]+/(?:nav_to[.]do[?]uri=)?{table}[.]do[?]sys_id=[0-9a-f]{{32}}", unquote(url), re.I
    ) is not None


def extract(text: str, cite: Cite, profile: StructuredProfile, patterns) -> Extraction:
    extraction = Extraction()
    heading = RECORD_HEADING.match(text)
    facts = record_facts(text)
    table = facts.get("Table", ("", 0))[0]
    number = heading.group("number") if heading is not None else ""
    node_type = next((kind for kind, pattern in profile.ticket_patterns if pattern.fullmatch(number)), None)
    if heading is None or node_type is None:
        extraction.warn("record_shape_unknown")
        return extraction
    title = heading.group("title").strip()
    first = cite(heading.start("number"))
    props = {"number": number, "title": clip(title, 200), "table": table, "stub": False}
    props.update({key: facts[label][0] for label, key in _SN_FIELDS.items() if label in facts})
    props.update({key: record_timestamp(facts[label][0]) for label, key in _SN_TIMES.items() if label in facts})
    record = extraction.node(node_type, ticket_key(node_type, number), f"{number} {clip(title, 80)}", first, **props)
    for label, edge, target_type, prefix in (
        ("Assignment group", "assigned_to_group", "AssignmentGroup", "group"),
        ("Business service", "affects_service", "Service", "service"),
        ("Configuration item", "affects_ci", "ConfigurationItem", "ci"),
    ):
        if label in facts:
            value, offset = facts[label]
            target = extraction.node(target_type, f"{prefix}:{value}", value, cite(offset), name=value)
            extraction.edge(edge, record, target, cite(offset))
    causes = {m.group(1) for pattern in profile.caused_by_patterns for m in pattern.finditer(text)}
    link_ticket_mentions(extraction, record, text, number, cite, profile, patterns, frozenset(causes))
    return extraction
