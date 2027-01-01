"""Reserve the write intent of one publication on its resolved provider target."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DocumentationWriteIntent, WorkflowRun
from ....models.runtime.documentation_publication import (
    DOCUMENTATION_SLOT,
    INTENT_POTENTIALLY_SENT_STATES,
    INTENT_RESERVED,
    INTENT_SUPERSEDED,
    intent_marker,
)
from ....time_utils import utc_now
from ...project.service import get_project_config
from ..external_step import pass_key
from ..records import record_event
from .failure_routes import NEEDS_CONFIGURATION
from .page import documentation_settings, page_title, recorded_output
from .publication_target import resolve_v2_target
from .write_intent import _PINNED, EVENT_RESERVED, PublicationIntentError, active_intent, transition


def _same_target(intent: DocumentationWriteIntent, pinned: dict[str, Any]) -> bool:
    return all((getattr(intent, key) or None) == (pinned.get(key) or None) for key in _PINNED)


async def reserve_publication_intent(db: AsyncSession, run: WorkflowRun, *, transport: Any = None,
                                     node_id: str | None = None) -> DocumentationWriteIntent:
    output = recorded_output(run)
    if output is None:
        raise PublicationIntentError("documentation_missing", "No feature documentation was recorded in this run.")
    settings = documentation_settings(await get_project_config(run.project_id, db))
    if settings is None:
        raise PublicationIntentError(NEEDS_CONFIGURATION, "The Workspace names no documentation space "
                                                          "(feature_documentation.confluence_space_key).")
    active = await active_intent(db, run)
    if active is not None and active.state in INTENT_POTENTIALLY_SENT_STATES:
        raise PublicationIntentError("reconcile_first", f"The earlier publication attempt {active.operation_id} may "
                                                        "have reached Confluence; it is reconciled before any new "
                                                        "publication is prepared.")
    title = page_title(run, dict(output.get("record") or {}))
    target = await resolve_v2_target(db, run, settings, title=title, transport=transport)
    if target.blockers:
        raise PublicationIntentError(target.blocker_code or "target_blocked", target.blockers[0],
                                     blockers=target.blockers)
    pinned = target.pinned()
    if active is not None:
        if _same_target(active, pinned):
            return active  # a retried pass (any pass key) keeps the intent and its marker
        await transition(db, active, INTENT_SUPERSEDED, superseded_at=utc_now())
    operation_id = uuid.uuid4().hex
    intent = DocumentationWriteIntent(
        operation_id=operation_id, marker=intent_marker(run.id, operation_id), run_id=run.id,
        slot=DOCUMENTATION_SLOT, node_id=str(node_id or run.current_node_id or ""),
        reserved_pass_key=pass_key(run, node_id), connection_id=target.connection_id, instance=target.instance,
        space_id=target.space_id, space_key=target.space_key, parent_id=target.parent_id,
        page_id=target.page_id, title=title, operation=target.operation, base_version=target.base_version,
        expected_version=1 if target.operation == "create" else int(target.base_version or 0) + 1,
        state=INTENT_RESERVED, state_version=0)
    try:
        async with db.begin_nested():
            db.add(intent)
    except IntegrityError:
        # Another reservation won the slot concurrently: the same target is the same intent.
        winner = await active_intent(db, run)
        if winner is not None and winner.state not in INTENT_POTENTIALLY_SENT_STATES and _same_target(winner,
                                                                                                       pinned):
            return winner
        raise PublicationIntentError("intent_busy", "Another publication intent was reserved for this run at the "
                                                    "same time; try again.") from None
    if superseded := (active.id if active is not None else None):
        await db.execute(update(DocumentationWriteIntent).where(DocumentationWriteIntent.id == superseded)
                         .values(superseded_by_id=intent.id).execution_options(synchronize_session=False))
    record_event(db, run, EVENT_RESERVED, node_id=intent.node_id, detail={
        "intent_id": intent.id, "operation_id": operation_id, "operation": intent.operation,
        "space_key": intent.space_key, "parent_id": intent.parent_id, "page_id": intent.page_id,
        "base_version": intent.base_version, "superseded": superseded})
    return intent


__all__ = ["reserve_publication_intent"]
