"""Escalated notes enter incident triage. Imported text is external."""

INCIDENT_TYPES = frozenset({"escalation"})


def item_source(row, desk):
    return "fieldnotes", True
