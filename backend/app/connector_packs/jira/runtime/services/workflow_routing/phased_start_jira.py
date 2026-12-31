"""The Jira issue of a chat's phased start: part of the same one confirmation (``phased_start``)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connector_registry import providers

from ...models import Session as AgentSession
from ...models import User, WorkItem
from ...models.runtime.secure_work import WorkItemSyncConfig
from .phased_start import update_proposal
from .ticket_start import chat_workspace_item

if TYPE_CHECKING:
    from ..workflow_runs.platform.dispatch import ToolOutcome

CREATE_TOOL = "create_jira_ticket"
READ_TOOL = "get_jira_ticket"
JIRA_SOURCE = "jira"
DEFAULT_SOURCE_INSTANCE = "default"  # the connector's own entry (the default connection)
_JIRA_WRITING_ACTIONS = ("work.create_stories",)
# The issue's record in the start's progress. Only a refusal before anything was sent is tried again.
JIRA_DISPATCHING = "dispatching"
JIRA_UNCERTAIN = "uncertain"
_TOOL_RAISED = "tool_exception"  # the registry's reason when the tool raised: the request may have reached Jira
NOT_INSTALLED = "the ticket connector is not installed"

logger = logging.getLogger(__name__)


def jira_installed() -> bool:
    return JIRA_SOURCE in providers()


def _text(value: Any) -> str:
    return str(value or "").strip()


def writes_jira(definition: dict[str, Any]) -> bool:
    configs = [dict(node.get("config") or {}) for node in definition.get("nodes") or [] if isinstance(node, dict)]
    actions = [_text(config.get("action") or config.get("tool")) for config in configs]
    return any(action.startswith("jira.") or action in _JIRA_WRITING_ACTIONS for action in actions)


async def _jira_intakes(db: AsyncSession, project_id: str | None) -> list[WorkItemSyncConfig]:
    if not project_id or not jira_installed():
        return []
    return list((await db.execute(select(WorkItemSyncConfig).where(
        WorkItemSyncConfig.project_id == project_id, WorkItemSyncConfig.source_type == JIRA_SOURCE,
        WorkItemSyncConfig.is_active.is_(True)))).scalars().all())


def _project_keys(config: WorkItemSyncConfig) -> set[str]:
    return {_text(key).upper() for key in dict(config.filters_json or {}).get("project_keys") or [] if _text(key)}


async def workspace_jira_projects(db: AsyncSession, project_id: str | None) -> set[str]:
    return set().union(*(_project_keys(config) for config in await _jira_intakes(db, project_id)))


async def workspace_jira_project(db: AsyncSession, project_id: str | None) -> str | None:
    keys = await workspace_jira_projects(db, project_id)
    return next(iter(keys)) if len(keys) == 1 else None


async def jira_scope(db: AsyncSession, *, project_id: str | None, named_project: str | None,
                     definition: dict[str, Any], item: dict[str, Any]) -> dict[str, Any] | None:
    if item["mode"] != "new" or not jira_installed():
        return None
    source = "request" if named_project else "workspace"
    key = named_project or (await workspace_jira_project(db, project_id) if writes_jira(definition) else None)
    if not key:
        return None
    return {"project_key": key, "issue_type": item["type_label"], "summary": item["title"], "source": source,
            "label": f"+ Jira {key}: {item['type_label']} '{item['title']}'"}


def _fields(jira: dict[str, Any], description: str) -> dict[str, Any]:
    # The type is ``jira_scope``'s own label under its canonical key: no model spelling to normalize here.
    return {"project_key": jira["project_key"], "summary": jira["summary"], "description": description,
            "issue_type": jira["issue_type"], "labels": ["workflow-run"]}


def _confirm_as_plan(session: AgentSession, fields: dict[str, Any], *, owner_id: str, approval_id: str | None) -> None:
    from ..run_capability.chat_write_plan import PLAN_METADATA_KEY, current_request, merged_plan, new_plan_id

    metadata = dict(session.metadata_ or {})
    current = metadata.get(PLAN_METADATA_KEY) if isinstance(metadata.get(PLAN_METADATA_KEY), dict) else None
    metadata[PLAN_METADATA_KEY] = merged_plan(current, {
        "plan_id": new_plan_id(), "user_message_id": current_request(metadata), "request": fields["summary"],
        "writes": [{"tool": CREATE_TOOL, "connection": None, "fields": fields}],
        "scope": [{"kind": "jira_project", "value": fields["project_key"]}], "approval_id": approval_id,
    }, confirmed_by=owner_id)
    session.metadata_ = metadata


async def _chat_context(db: AsyncSession, session: AgentSession, owner_id: str) -> Any:
    from app.tool_contracts.context import ToolContext

    from ..project import get_project_config
    from ..run_capability.declared import capability_from_run_profile

    config = {**await get_project_config(session.project_id, db), "project_id": session.project_id}
    capability = capability_from_run_profile(dict(session.metadata_ or {}).get("execution_profile"))
    return ToolContext(user_id=owner_id, project_ids=[session.project_id], roles=[], session_id=session.id,
                       project_config=config, db=db, run_capability=capability.tool_context_state())


def settled_jira(jira: dict[str, Any]) -> dict[str, Any]:
    if jira.get("state") != JIRA_DISPATCHING:
        return dict(jira)
    return {"state": JIRA_UNCERTAIN, "error": "the call was interrupted"}


def _receipt(outcome: ToolOutcome, fields: dict[str, Any]) -> dict[str, Any]:

    key = _text(outcome.result.get("ticket_id")) if outcome.ok else ""
    if key:
        return {"key": key, "id": _text(outcome.result.get("id")) or None, "project_key": fields["project_key"],
                "issue_type": fields["issue_type"]}
    execution = outcome.result.get("tool_execution")
    raised = isinstance(execution, dict) and execution.get("reason") == _TOOL_RAISED
    # A result the content check withheld came from a call that ran.
    if outcome.ok or raised or "content_policy" in outcome.result:
        return {"state": JIRA_UNCERTAIN, "error": "no confirmed issue key was received"}
    return {"error": outcome.reason}


async def create_jira_issue(db: AsyncSession, *, session: AgentSession, owner_id: str, jira: dict[str, Any],
                            description: str, approval_id: str | None, user_message_id: str,
                            progress: dict[str, Any]) -> dict[str, Any]:
    from ..run_capability.chat_writes import chat_connector_writes_enabled
    from ..session_contracts.paused_turns import CURRENT_TURN_USER_MESSAGE_KEY
    from ..workflow_runs.platform.dispatch import dispatch_prepared
    from ..workspace_access.memberships import get_user_project_ids

    if not jira_installed():  # a card drafted before the connector was removed
        return {"error": NOT_INSTALLED}
    if session.project_id not in await get_user_project_ids(owner_id, db):
        return {"error": "User is not allowed to access this project"}
    fields = _fields(jira, description)
    context = await _chat_context(db, session, owner_id)
    if not chat_connector_writes_enabled(context):
        return {"error": "this chat may not write through its connections"}
    if user_message_id:
        session.metadata_ = {**dict(session.metadata_ or {}), CURRENT_TURN_USER_MESSAGE_KEY: user_message_id}
    _confirm_as_plan(session, fields, owner_id=owner_id, approval_id=approval_id)
    # Stored before the call: whatever interrupts it, a retry finds the marker. The commit also ends the write
    # transaction, so nothing waits for Jira's answer.
    progress["jira"] = {"state": JIRA_DISPATCHING}
    update_proposal(session, started=dict(progress))
    await db.commit()
    try:
        answer = await dispatch_prepared(CREATE_TOOL, fields, context)
    except Exception:  # noqa: BLE001 - transport exceptions may include private request details
        await db.commit()
        return {"state": JIRA_UNCERTAIN, "error": "the issue creation could not be confirmed"}
    await db.commit()
    return _receipt(answer, fields)


async def jira_work_item(db: AsyncSession, *, user: User, project_id: str, item: dict[str, Any],
                         jira: dict[str, Any]) -> WorkItem:
    from fastapi import HTTPException
    from sqlalchemy.exc import IntegrityError

    from ..secure_work.access import WORK_ITEM_NOT_FOUND
    from ..workspace_access.memberships import get_user_project_ids

    if project_id not in await get_user_project_ids(user.id, db):
        raise HTTPException(status_code=403, detail="User is not allowed to access this project")
    if not jira_installed():  # stored items stay readable; no new one is bound to a source nobody can read
        raise HTTPException(status_code=409, detail=f"The Work item cannot be linked: {NOT_INSTALLED}")
    intakes = await _jira_intakes(db, project_id)
    intake = next((config for config in intakes if jira["project_key"] in _project_keys(config)),
                  intakes[0] if len(intakes) == 1 else None)
    row = WorkItem(project_id=project_id, sync_config_id=intake.id if intake else None, source_type=JIRA_SOURCE,
                   source_instance=intake.source_instance if intake else DEFAULT_SOURCE_INSTANCE,
                   source_id=jira.get("id"), source_project_key=jira["project_key"], source_key=jira["key"],
                   title=item["title"][:500], description=item["description"] or None,
                   issue_type=jira["issue_type"], reporter=user.username, work_state="intake")
    try:
        async with db.begin_nested():
            db.add(row)
            await db.flush()
        return row
    except IntegrityError:
        pass
    synced = await chat_workspace_item(db, user, project_id, (await db.execute(select(WorkItem).where(
        WorkItem.source_type == JIRA_SOURCE, WorkItem.source_instance == row.source_instance,
        WorkItem.source_key == row.source_key))).scalars().first())
    if synced is None:  # missing, or another Workspace's: the same answer
        raise HTTPException(status_code=404, detail=WORK_ITEM_NOT_FOUND)
    return synced


async def read_jira_issue(db: AsyncSession, *, session: AgentSession, key: str) -> dict[str, Any] | None:
    from ..workflow_runs.platform.dispatch import dispatch_prepared

    if not session.project_id or not jira_installed():
        return None
    try:
        context = await _chat_context(db, session, session.user_id)
        outcome = await dispatch_prepared(READ_TOOL, {"ticket_id": key}, context)
    except Exception:  # noqa: BLE001 - an unreadable issue only means the card cannot bind it
        logger.info("workflow_start.jira_read_failed", extra={"session_id": session.id}, exc_info=True)
        return None
    result = outcome.result if outcome.ok else {}
    title = _text(result.get("summary"))
    if not title:
        return None
    return {"key": _text(result.get("ticket_id")) or key, "title": title,
            "description": _text(result.get("description")), "issue_type": _text(result.get("issue_type"))}


__all__ = ["chat_workspace_item", "create_jira_issue", "jira_installed", "jira_scope", "jira_work_item",
           "read_jira_issue", "settled_jira", "workspace_jira_project", "workspace_jira_projects", "writes_jira"]
