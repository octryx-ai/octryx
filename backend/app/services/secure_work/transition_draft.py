"""The local draft of a transition: its target state, mapped source write and conflict, before any remote read."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ...models import WorkItem, WorkItemWorkflowDefinition
from ...models.runtime.work_persistence_compat import PREVIEW_KEY, WRITES_KEY
from ...time_utils import ensure_utc
from .public_aliases import aliased, given
from .source_write_back import will_write_source
from .sync_policy import mapped_status, mapped_transition
from .work_item_values import object_value, string_list
from .workflow_states import normalize_workflow_mappings, normalize_workflow_states, state_key, text_or_none


def build_transition_preview(
    *,
    work_item: WorkItem,
    workflow: WorkItemWorkflowDefinition,
    payload: dict[str, Any],
) -> dict[str, Any]:
    to_state = state_key(payload.get("to_state"))
    states = normalize_workflow_states(workflow.states_json)
    state_keys = {state["key"] for state in states}
    if not to_state:
        return _invalid_preview(work_item, workflow, to_state="", error="to_state is required")
    if to_state not in state_keys:
        return _invalid_preview(work_item, workflow, to_state=to_state, error=f"Unknown workflow state: {to_state}")
    mappings = normalize_workflow_mappings(workflow.mappings_json, states=states)
    mapping = mappings.get(to_state, {})
    conflict = _conflict(work_item, given(payload, "source_updated_at", "UPDATED_AT_ALIAS"))
    sync_preview = {
        "mode": "dry_run",
        WRITES_KEY: False,
        "target_status": text_or_none(mapped_status(mapping)),
        "transition": text_or_none(mapped_transition(mapping)),
        "comment_template": str(mapping.get("comment_template") or "").strip(),
        "labels": string_list(mapping.get("labels")),
        "custom_fields": object_value(mapping.get("custom_fields")),
        "sync_back": bool(mapping.get("sync_back", False)),
        "local_only": not bool(mapping.get("sync_back", False)),
    }
    preview = {
        "valid": True,
        "error": None,
        "workflow_id": workflow.id,
        "work_item_id": work_item.id,
        "source_key": work_item.source_key,
        "from_state": work_item.work_state,
        "to_state": to_state,
        "reason": str(payload.get("reason") or "").strip(),
        PREVIEW_KEY: sync_preview,
        "conflict": conflict,
    }
    # The preview tells the truth about the apply (its effects follow in ``finish_preview``).
    sync_preview[WRITES_KEY] = will_write_source(work_item, workflow, sync_preview)
    sync_preview["effects"] = []
    return preview


def _source_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return ensure_utc(parsed).replace(tzinfo=None)  # stored datetimes are naive UTC


def _conflict(work_item: WorkItem, source_updated_at: Any) -> dict[str, Any]:
    external_updated_at = _source_time(source_updated_at)
    if external_updated_at is None:
        return {"has_conflict": False, "reason": None}
    last_seen = work_item.last_source_updated_at
    has_conflict = last_seen is not None and external_updated_at > last_seen
    return {
        "has_conflict": has_conflict,
        "reason": "source_changed_after_last_sync" if has_conflict else None,
        "last_source_updated_at": last_seen.isoformat() if last_seen else None,
        "source_updated_at": external_updated_at.isoformat(),
        **aliased("UPDATED_AT_ALIAS", external_updated_at.isoformat()),
    }


def _invalid_preview(
    work_item: WorkItem,
    workflow: WorkItemWorkflowDefinition,
    *,
    to_state: str,
    error: str,
) -> dict[str, Any]:
    return {
        "valid": False,
        "error": error,
        "workflow_id": workflow.id,
        "work_item_id": work_item.id,
        "source_key": work_item.source_key,
        "from_state": work_item.work_state,
        "to_state": to_state,
        "reason": "",
        PREVIEW_KEY: {
            "mode": "dry_run",
            WRITES_KEY: False,
            "target_status": None,
            "transition": None,
            "comment_template": "",
            "labels": [],
            "custom_fields": {},
            "sync_back": False,
            "local_only": True,
            "effects": [],
        },
        "conflict": {"has_conflict": False, "reason": None},
    }


__all__ = ["build_transition_preview"]
