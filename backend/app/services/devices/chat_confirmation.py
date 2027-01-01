"""The owner's chat approval as the change confirmation of a device job."""

from __future__ import annotations

import json
import posixpath
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, DeviceJob, DeviceJobApproval, Session
from ...models.security.oauth_provider import OAuthGrant
from ..agent_gateway.capability import DELIVER_COMMAND_PREFIXES, FILE_MUTATION_TOOLS
from ..agent_gateway.tool_check import DECISION_DENY, SHELL_TOOL_NAMES, ToolDecision, candidate_paths, shell_command
from ..command_analysis.command_match import segment_matches
from ..command_analysis.command_parser import command_segments
from .job_state import ACTIVE_STATUSES, DECISION_ALLOW_JOB_EDITS, MAX_PREVIEW_CHARS, input_digest

SETTING_KEY = "chat_approvals_confirm_changes"
DECISION_ASK = "ask"
STATE_NEEDS_APPROVAL = "needs_approval"
REASON_ASKED = "device_chat_confirmation"
REASON_OUTSIDE_FOLDER = "outside_device_job_folder"
REASON_DELIVER = "capability_deliver_required"
CAPABILITY_READ_ONLY_REASON = "capability_read_only"
AUDIT_REQUESTED = "device.job.change_confirmation_requested"
AUDIT_CONFIRMED = "device.job.change_confirmed"
WRITE_TOOLS = FILE_MUTATION_TOOLS | SHELL_TOOL_NAMES
_ASK_MESSAGE = ("This would change files or state. On your own device, your approval in the Octryx chat "
                "confirms the change.")


def tool_preview(tool: str, tool_input: dict[str, Any]) -> str:
    if command := shell_command(tool, tool_input):
        text = command
    elif isinstance(tool_input.get("file_path"), str):
        text = tool_input["file_path"]
    else:
        text = json.dumps(tool_input, ensure_ascii=False, default=str)
    return text[:MAX_PREVIEW_CHARS]


def _within(path: str, root: str) -> bool:
    normalized, base = posixpath.normpath(path), posixpath.normpath(root)
    return normalized == base or normalized.startswith(base.rstrip("/") + "/")


def _delivers(command: str) -> bool:
    return any(segment_matches(segment, prefix) for segment in command_segments(command) or []
               for prefix in DELIVER_COMMAND_PREFIXES)


async def _pool_runner_grant(db: AsyncSession, grant: OAuthGrant) -> bool:
    from ...models.security.device import UserDevice
    from .runner_pool import is_pool_runner

    device = await db.get(UserDevice, grant.device_id)
    return device is not None and device.owner_user_id == grant.user_id and await is_pool_runner(db, device)


async def device_job_for_hook(db: AsyncSession, *, session: Session, grant_id: str | None,
                              hook_input: dict[str, Any]) -> DeviceJob | None:
    grant = await db.get(OAuthGrant, grant_id) if grant_id else None
    if grant is None or not grant.device_id or grant.revoked_at is not None:
        return None
    if grant.user_id != session.user_id and not await _pool_runner_grant(db, grant):
        return None  # a server runner's grant runs the person's turn; any other grant only its own user's
    cwd = str(hook_input.get("cwd") or "")
    if not cwd.startswith("/"):
        return None
    jobs = (await db.execute(select(DeviceJob).where(
        DeviceJob.device_id == grant.device_id, DeviceJob.owner_user_id == session.user_id,
        DeviceJob.workspace_id == session.project_id, DeviceJob.status.in_(ACTIVE_STATUSES),
    ).order_by(DeviceJob.created_at.desc()))).scalars().all()
    candidates = [job for job in jobs if _within(cwd, job.folder)]
    claude_session = str(hook_input.get("session_id") or "")
    for job in candidates:
        if claude_session and job.claude_session_id == claude_session:
            return job
    return candidates[0] if len(candidates) == 1 else None


def _audit(db: AsyncSession, job: DeviceJob, action: str, details: dict[str, Any]) -> None:
    db.add(AuditLog(user_id=job.owner_user_id, session_id=job.session_id, action=action, resource_type="device_job",
                    resource_id=job.id, project_id=job.workspace_id, details={"device_id": job.device_id, **details}))


async def _job_edits_approval(db: AsyncSession, job: DeviceJob) -> DeviceJobApproval | None:
    return (await db.execute(select(DeviceJobApproval).where(
        DeviceJobApproval.job_id == job.id, DeviceJobApproval.status == "allowed_job_edits",
    ).order_by(DeviceJobApproval.decided_at.desc()).limit(1))).scalar_one_or_none()


async def chat_confirmed_change(db: AsyncSession, *, session: Session, grant_id: str | None,
                                hook_input: dict[str, Any], denial: ToolDecision) -> dict[str, Any] | None:
    if denial.reason != CAPABILITY_READ_ONLY_REASON:
        return None
    tool = str(hook_input.get("tool_name") or "")
    tool_input = hook_input.get("tool_input") if isinstance(hook_input.get("tool_input"), dict) else {}
    if tool not in WRITE_TOOLS:
        return None
    job = await device_job_for_hook(db, session=session, grant_id=grant_id, hook_input=hook_input)
    if job is None:
        return None
    from .workspace_policy import workspace_device_setting

    if await workspace_device_setting(db, job.workspace_id, SETTING_KEY) is not True:
        return None
    if tool in FILE_MUTATION_TOOLS:
        raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        paths = candidate_paths(raw, str(hook_input.get("cwd") or ""))[-1:] if raw else []
        if not paths or not _within(paths[0], job.folder) or posixpath.normpath(paths[0]) == posixpath.normpath(
                job.folder):
            return ToolDecision(DECISION_DENY, "denied", REASON_OUTSIDE_FOLDER, REASON_OUTSIDE_FOLDER.replace("_", "-"),
                                f"Changes on a device job stay inside its folder {job.folder}.").to_payload()
        edits = await _job_edits_approval(db, job)
        if edits is not None:
            _audit(db, job, AUDIT_CONFIRMED, {"tool": tool, "approver_user_id": job.owner_user_id,
                                              "via": DECISION_ALLOW_JOB_EDITS, "approval_id": edits.id,
                                              "input_digest": input_digest(tool_preview(tool, tool_input))})
            await db.flush()
            return {"decision": "allow", "state": "allowed", "reason": REASON_ASKED, "rule_id": None, "message": ""}
    elif _delivers(shell_command(tool, tool_input) or ""):
        return ToolDecision(DECISION_DENY, "denied", REASON_DELIVER, REASON_DELIVER.replace("_", "-"),
                            "Pushing or opening a pull request needs a confirmed deliver workflow.").to_payload()
    _audit(db, job, AUDIT_REQUESTED, {"tool": tool, "input_digest": input_digest(tool_preview(tool, tool_input))})
    await db.flush()
    return {"decision": DECISION_ASK, "state": STATE_NEEDS_APPROVAL, "reason": REASON_ASKED, "rule_id": None,
            "message": _ASK_MESSAGE}


async def audit_confirmed_write(db: AsyncSession, job: DeviceJob, approval: DeviceJobApproval, decision: str) -> None:
    if approval.tool not in WRITE_TOOLS or approval.status not in ("allowed", "allowed_job_edits"):
        return
    asked = (await db.execute(select(AuditLog.details).where(
        AuditLog.resource_type == "device_job", AuditLog.resource_id == job.id, AuditLog.action == AUDIT_REQUESTED,
    ).order_by(AuditLog.created_at.desc()).limit(50))).scalars().all()
    if not any(isinstance(details, dict) and details.get("tool") == approval.tool
               and details.get("input_digest") == approval.input_digest for details in asked):
        return
    _audit(db, job, AUDIT_CONFIRMED, {"tool": approval.tool, "approver_user_id": approval.decided_by,
                                      "via": decision, "approval_id": approval.id,
                                      "input_digest": approval.input_digest})
    await db.flush()


__all__ = ["AUDIT_CONFIRMED", "AUDIT_REQUESTED", "SETTING_KEY", "audit_confirmed_write", "chat_confirmed_change",
           "device_job_for_hook", "tool_preview"]
