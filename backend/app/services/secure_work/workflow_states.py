"""The states and per-state source mappings of a workflow definition, normalized."""

from __future__ import annotations

from typing import Any

from .sync_policy import mapped_status, mapped_transition
from .work_item_values import object_value, string_list

DEFAULT_WORKFLOW_STATES: tuple[dict[str, str], ...] = (
    {"key": "intake", "label": "Intake", "description": "Imported work awaiting triage."},
    {"key": "clarification", "label": "Clarification", "description": "Needs product, team, or source clarification."},
    {"key": "ready_for_plan", "label": "Ready for plan", "description": "Scope is clear enough to plan."},
    {"key": "planning", "label": "Planning", "description": "Implementation plan is being prepared."},
    {"key": "plan_review", "label": "Plan review", "description": "Human review of plan and risk."},
    {"key": "ready_for_development", "label": "Ready for development", "description": "Approved for implementation."},
    {"key": "development", "label": "Development", "description": "Code or configuration change is in progress."},
    {"key": "validation", "label": "Validation", "description": "Automated and manual validation is running."},
    {"key": "review", "label": "Review", "description": "Pull request or change review is active."},
    {"key": "changes_requested", "label": "Changes requested", "description": "Reviewer requested changes."},
    {"key": "ready_to_merge", "label": "Ready to merge", "description": "Approved and ready for merge."},
    {"key": "done", "label": "Done", "description": "Work is complete."},
    {"key": "blocked", "label": "Blocked", "description": "Progress is blocked and needs attention."},
    {"key": "rejected", "label": "Rejected", "description": "Work will not be executed."},
)

def text_or_none(value: Any) -> str | None:
    return str(value or "").strip() or None


def state_key(value: Any) -> str:
    return str(value or "").strip().lower().replace(" ", "_")[:80]


def normalize_workflow_states(value: Any) -> list[dict[str, str]]:
    raw_states = value if isinstance(value, list) and value else list(DEFAULT_WORKFLOW_STATES)
    states: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in raw_states:
        if isinstance(entry, str):
            key = state_key(entry)
            label = entry.replace("_", " ").strip().title()
            description = ""
        elif isinstance(entry, dict):
            key = state_key(entry.get("key") or entry.get("name"))
            label = str(entry.get("label") or key.replace("_", " ").title()).strip()
            description = str(entry.get("description") or "").strip()
        else:
            continue
        if not key or key in seen:
            continue
        seen.add(key)
        states.append({"key": key, "label": label[:120], "description": description[:500]})
    return states or list(DEFAULT_WORKFLOW_STATES)


def normalize_workflow_mappings(value: Any, *, states: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    # Keys are normalized like the validation does ("Development" is "development"), never dropped.
    raw = {state_key(key): entry for key, entry in object_value(value).items()}
    normalized: dict[str, dict[str, Any]] = {}
    for state in states:
        key = state["key"]
        entry = object_value(raw.get(key))
        # The source-neutral names (``sync_policy``).
        normalized[key] = {
            "source_status": text_or_none(mapped_status(entry)),
            "source_transition": text_or_none(mapped_transition(entry)),
            "comment_template": str(entry.get("comment_template") or "").strip(),
            "labels": string_list(entry.get("labels")),
            "custom_fields": object_value(entry.get("custom_fields")),
            "sync_back": bool(entry.get("sync_back", False)),
        }
    return normalized


__all__ = ["DEFAULT_WORKFLOW_STATES", "normalize_workflow_mappings", "normalize_workflow_states", "state_key",
           "text_or_none"]
