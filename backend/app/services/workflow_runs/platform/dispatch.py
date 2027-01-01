"""Dispatch one governed tool for a run, and read its outcome as a closed state."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.context import ToolContext

from ....models import Session, WorkflowRun
from ...data_access.new_work_hold import new_work_held
from ...project.service import get_project_config
from ...run_capability.declared import SOURCE_FLOW_DEFINITION, declared_run_capability
from ...workflow_run_contracts.actions import APPROVAL_PENDING, FAILED, SUCCEEDED, ToolOutcome
from ..phase_workspace import RECREATE_ACTION, run_working_copy
from ..records import main_session_id
from .write_hold import HELD_CODE, HELD_REASON, run_writes_held
from .write_repeatability import may_write_externally

_FAILED_STATUSES = frozenset({"error", "failed", "denied", "blocked", "refused", "timeout"})

# Failure classes (closed): the first five are recoverable by a person (``action_failures.RECOVERABLE``).
CLASS_ALREADY_EXISTS = "already_exists"
CLASS_NOT_CONFIGURED = "not_configured"
CLASS_PERMISSION = "permission"
CLASS_TRANSIENT = "transient"
CLASS_EXTERNAL = "external"
CLASS_BRANCH_CONFLICT = "branch_conflict"
CLASS_PR_CONFLICT = "pr_conflict"
CLASS_INVALID = "invalid"
CLASS_SAFETY = "safety"
CLASS_REJECTED = "rejected"
CLASS_ENVIRONMENT_NOT_READY = "environment_not_ready"
CLASS_WORKSPACE_DIRTY = "workspace_dirty"
CLASS_NEEDS_FIX = "needs_fix"
# A write-back definition of another Workspace than the Work item's: a configuration error, never retried.
CLASS_SCOPE_MISMATCH = "scope_mismatch"
# The change is over the pull request size limit (``pr_size``): a person splits it or a Workspace admin opens it.
CLASS_TOO_LARGE = "too_large"
# "environment": the platform's own disk or runtime (``connectors.git_errors`` disk), never the service's.
_STATUS_CLASSES = {"timeout": CLASS_TRANSIENT, "denied": CLASS_PERMISSION, "refused": CLASS_PERMISSION,
                   "environment": CLASS_ENVIRONMENT_NOT_READY}
COPY_MISSING_REASON = (f"this action works in the run's working copy, which is missing on the server. {RECREATE_ACTION}"
                       ": the platform re-creates it from the run's repository and branch; then retry the action")
NO_COPY_REASON = ("this action works in the run's working copy, but the run has none on the server (it was never "
                  "prepared there); create the run's branch on the server first")


def class_of_status_code(code: Any) -> str:
    if type(code) is not int or code < 400:
        return ""
    if code in (401, 403):
        return CLASS_PERMISSION
    if code == 404:
        return CLASS_NOT_CONFIGURED
    if code == 409:
        return CLASS_ALREADY_EXISTS
    if code in (408, 425, 429) or code >= 500:
        return CLASS_TRANSIENT
    return CLASS_EXTERNAL


def class_of_exception(error: BaseException) -> str:
    if isinstance(error, TimeoutError | ConnectionError):
        return CLASS_TRANSIENT
    if isinstance(error, PermissionError):
        return CLASS_PERMISSION
    return CLASS_EXTERNAL


def held_outcome() -> ToolOutcome:
    # Recoverable: the run pauses at the step, and its retry after the resume sends it.
    return ToolOutcome(FAILED, {"code": HELD_CODE}, HELD_REASON, failure_class=CLASS_PERMISSION)


def revoked_outcome() -> ToolOutcome:
    from ..execution_authority import ACCESS_REVOKED, ACCESS_REVOKED_MESSAGE

    # The execution record proves to ``external_writes`` that nothing was sent: the step is not looked up as uncertain.
    record = {"status": "denied", "reason": ACCESS_REVOKED}
    return ToolOutcome(FAILED, {"code": ACCESS_REVOKED, "tool_execution": record}, ACCESS_REVOKED_MESSAGE,
                       failure_class=CLASS_PERMISSION)


async def requester_refusal(db: AsyncSession, run: WorkflowRun) -> ToolOutcome | None:
    # A step that writes without ``dispatch_tool`` asks this as the last thing before it sends.
    from ..execution_authority import refuse_revoked_call

    return revoked_outcome() if await refuse_revoked_call(db, run) else None


def read_outcome(result: Any) -> ToolOutcome:
    payload = result if isinstance(result, dict) else {"result": result}
    if payload.get("approval_required") and payload.get("approval_id") and payload.get("approval_status") == "pending":
        return ToolOutcome(APPROVAL_PENDING, payload, "waits for the tool approval", str(payload["approval_id"]))
    status = str(payload.get("status") or "").strip().lower()
    failure_class = class_of_status_code(payload.get("status_code")) or _STATUS_CLASSES.get(status, CLASS_EXTERNAL)
    if payload.get("error"):
        error = payload["error"]
        text = error.get("message") if isinstance(error, dict) else error
        return ToolOutcome(FAILED, payload, str(text or "the tool failed")[:500], failure_class=failure_class)
    if status in _FAILED_STATUSES:
        return ToolOutcome(FAILED, payload, f"status {status}", failure_class=failure_class)
    return ToolOutcome(SUCCEEDED, payload)


def run_root(run: WorkflowRun, tool: str, arguments: dict[str, Any]) -> tuple[str | None, str]:
    from .repo_ref import TOOLS

    prepares_copy = tool in {tools["prepare"] for tools in TOOLS.values()}
    copy = None if prepares_copy else run_working_copy(run)
    local_path = str(arguments.get("local_path") or "").strip()
    if local_path and not prepares_copy:
        if copy is None:
            return "", COPY_MISSING_REASON if dict(run.context or {}).get("local_path") else NO_COPY_REASON
        if not Path(local_path).expanduser().resolve().is_relative_to(copy):
            return "", f"local_path must stay inside the run's working copy: {copy}"
    return (str(copy) if copy is not None else None), ""


async def tool_context(db: AsyncSession, run: WorkflowRun, capability_class: str, *,
                       workspace_root: str | None = None, typed_action: bool = True) -> ToolContext:
    from ....runtime_lifecycle import get_platform_runtime
    from ...session_workspace.workspace import resolve_session_workspace_root

    session_id = await main_session_id(db, run)
    session = await db.get(Session, session_id) if session_id else None
    if workspace_root is None and session is not None:
        workspace_root = str(await resolve_session_workspace_root(db, session))
    capability = declared_run_capability(capability_class, source=SOURCE_FLOW_DEFINITION)
    return ToolContext(
        user_id=run.requested_by, project_ids=[run.project_id] if run.project_id else [], roles=[],
        session_id=session_id, project_config=await get_project_config(run.project_id, db), db=db,
        run_capability=capability.tool_context_state(), workspace_root=workspace_root,
        workflow_platform_action=typed_action, run_tools=get_platform_runtime().workflow_actions.run_tools,
    )


async def dispatch_tool(
    db: AsyncSession, run: WorkflowRun, tool: str, arguments: dict[str, Any], *, capability_class: str,
    workspace_root: str | None = None, typed_action: bool = True,
) -> ToolOutcome:
    from ..handoff.lifecycle import guard_receiver

    await guard_receiver(db, run)
    if revoked := await requester_refusal(db, run):
        return revoked

    if workspace_root is None:
        workspace_root, refused = run_root(run, tool, arguments)
        if refused:
            return ToolOutcome(FAILED, {}, refused, failure_class=CLASS_NOT_CONFIGURED)
    context = await tool_context(db, run, capability_class, workspace_root=workspace_root, typed_action=typed_action)
    if (await run_writes_held(db, run)
            and await may_write_externally(db, run.project_id, tool, arguments, capability_class)):
        return held_outcome()
    return await _executed(tool, arguments, context)


async def dispatch_prepared(tool: str, arguments: dict[str, Any], context: ToolContext) -> ToolOutcome:
    # Keep the caller's authorization context. A transport error leaves delivery uncertain.
    from ....fence_marks import unfenced_result
    from ....runtime_lifecycle import get_platform_runtime

    # A platform action keeps the system's own text (Work items, PR titles). The fence is for models only.
    answer = await get_platform_runtime().workflow_actions.tools.execute_tool_with_plugins(tool, arguments, context)
    return read_outcome(unfenced_result(answer))


async def _executed(tool: str, arguments: dict[str, Any], context: ToolContext) -> ToolOutcome:
    from app.tool_contracts.results import safe_tool_error_message

    try:
        return await dispatch_prepared(tool, arguments, context)
    except Exception as error:  # a tool that raises is a failed step, recorded with its reason
        return ToolOutcome(FAILED, {}, f"{type(error).__name__}: {safe_tool_error_message(error)}"[:500],
                           failure_class=class_of_exception(error))


async def dispatch_as(db: AsyncSession, *, user_id: str, project_id: str, tool: str, arguments: dict[str, Any],
                      capability_class: str) -> ToolOutcome:
    # A read made as a person outside any run (a flow's change watch): no session, no working copy, no handoff.
    from ...tool_approval.rules import tool_approval_requirement
    from ..execution_authority import person_may_act

    if (await new_work_held(db, project_id, person_id=user_id)
            and await may_write_externally(db, project_id, tool, arguments, capability_class)):
        return held_outcome()
    config = await get_project_config(project_id, db)
    if tool_approval_requirement(tool, config).required:  # nobody answers a card that every poll would raise again
        return ToolOutcome(APPROVAL_PENDING, {}, "The tool needs an approval for every call.")
    if not await person_may_act(db, user_id, project_id):
        return revoked_outcome()
    capability = declared_run_capability(capability_class, source=SOURCE_FLOW_DEFINITION)
    context = ToolContext(user_id=user_id, project_ids=[project_id], roles=[], session_id=None,
                          project_config=config, db=db,
                          run_capability=capability.tool_context_state(), workspace_root=None,
                          workflow_platform_action=True)
    return await _executed(tool, arguments, context)


__all__ = ["APPROVAL_PENDING", "FAILED", "SUCCEEDED", "ToolOutcome", "class_of_exception", "class_of_status_code",
           "dispatch_as", "dispatch_prepared", "dispatch_tool", "held_outcome", "read_outcome", "requester_refusal",
           "revoked_outcome",
           "run_root", "tool_context"]
