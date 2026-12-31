"""Validate the event types, schema versions and fields declared by plugin triggers."""

from __future__ import annotations

import re
from typing import Any

from .events_version import MAX_ACCEPTED, MAX_VERSION, declared_versions
from .manifest import _plain, issue

TRIGGER_TYPE = re.compile(r"[a-z][a-z0-9_.]{1,39}")
SUBJECT_KIND = re.compile(r"[a-z][a-z0-9_]{1,39}")
FIELD_NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
MAX_TRIGGERS = 20
MAX_FIELDS = 20
# Keys the trigger outbox and the When matcher give a meaning of their own; a plugin field never takes one.
RESERVED_DATA_KEYS = frozenset({"previous", "raw", "truncated"})
_KEYS = {"type", "title", "subject_kind", "fields", "schema_version", "accepts"}


def _entry(entry: dict[str, Any], path: str, issues: list[dict[str, str]]) -> dict[str, Any] | None:
    if unknown := sorted(map(str, set(entry) - _KEYS)):
        issues.append(issue("manifest_unknown_key", f"'{path}' does not take {', '.join(unknown)}.", path))
    kind, subject = str(entry.get("type") or ""), str(entry.get("subject_kind") or "")
    if not TRIGGER_TYPE.fullmatch(kind):
        issues.append(issue("manifest_trigger_type_invalid", f"'{path}.type' is a-z, 0-9, '_' and '.'.", path))
        return None
    if not SUBJECT_KIND.fullmatch(subject):
        issues.append(issue("manifest_trigger_subject_invalid", f"'{path}.subject_kind' is a-z, 0-9 and '_'.", path))
        return None
    fields = entry.get("fields") or []
    if not isinstance(fields, list) or len(fields) > MAX_FIELDS or not all(
            isinstance(name, str) and FIELD_NAME.fullmatch(name) for name in fields):
        issues.append(issue("manifest_trigger_fields_invalid",
                            f"'{path}.fields' lists at most {MAX_FIELDS} field names (a-z, 0-9, '_').", path))
        return None
    if reserved := sorted(set(fields) & RESERVED_DATA_KEYS):
        issues.append(issue("manifest_trigger_field_reserved",
                            f"'{path}.fields' may not name {', '.join(reserved)}: Octryx uses these keys.", path))
        return None
    if (versions := declared_versions(entry)) is None:
        issues.append(issue("manifest_trigger_version_invalid",
                            f"'{path}.schema_version' is a whole number from 1 to {MAX_VERSION}; 'accepts' lists at "
                            f"most {MAX_ACCEPTED} of them.", path))
        return None
    title = _plain(entry.get("title"), f"{path}.title", issues)[:120] or kind
    return {"type": kind, "title": title, "subject_kind": subject, "fields": sorted(set(fields)), **versions}


def parse_triggers(raw: Any, issues: list[dict[str, str]]) -> list[dict[str, Any]]:
    if raw in (None, []):
        return []
    if not isinstance(raw, list) or len(raw) > MAX_TRIGGERS:
        issues.append(issue("manifest_field_invalid", f"'contributes.triggers' is a list of at most {MAX_TRIGGERS}.",
                            "contributes.triggers"))
        return []
    triggers: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(raw):
        path = f"contributes.triggers[{index}]"
        if not isinstance(entry, dict):
            issues.append(issue("manifest_field_invalid", f"'{path}' is a mapping.", path))
            continue
        if (parsed := _entry(entry, path, issues)) is None:
            continue
        if parsed["type"] in triggers:
            issues.append(issue("manifest_trigger_duplicate", f"The trigger '{parsed['type']}' is declared twice.",
                                path))
            continue
        triggers[parsed["type"]] = parsed
    return list(triggers.values())


__all__ = ["MAX_FIELDS", "MAX_TRIGGERS", "RESERVED_DATA_KEYS", "TRIGGER_TYPE", "parse_triggers"]
