"""Match a tracker transition by name, status, or an unambiguous category."""

from typing import Any


def resolve_transition(
    available: list[dict[str, Any]],
    *,
    jira_transition: str | None,
    jira_status: str | None,
    status_category: str | None = None,
) -> dict[str, Any] | None:
    wanted_transition = str(jira_transition or "").strip().lower()
    wanted_status = str(jira_status or "").strip().lower()
    for entry in available:
        name = str(entry.get("name") or "").strip().lower()
        to_status = str(((entry.get("to") or {}).get("name")) or "").strip().lower()
        if wanted_transition and name == wanted_transition:
            return entry
        if wanted_status and to_status == wanted_status:
            return entry
    wanted_category = str(status_category or "").strip().lower()
    if wanted_transition or wanted_status or not wanted_category:
        return None
    in_category = [entry for entry in available if _target_category(entry) == wanted_category]
    # None or several in the category is no match, never a guess
    return in_category[0] if len(in_category) == 1 else None


def _target_category(entry: dict[str, Any]) -> str:
    target = entry.get("to") if isinstance(entry.get("to"), dict) else {}
    category = target.get("statusCategory") if isinstance(target.get("statusCategory"), dict) else {}
    return str(category.get("key") or "").strip().lower()
