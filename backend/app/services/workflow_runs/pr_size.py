"""The pull request size limit: the workflow's ``pr_size_limit_lines``, a Workspace's ``device_runs`` override, the
plan phase told up front, and ``scm.open_pr`` refusing one pull request over it (the run pauses for a person)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...models import User, WorkflowRun
from ...time_utils import utc_now
from ..workflow_run_contracts.size_limit import MAX_LIMIT as MAX_LIMIT
from ..workflow_run_contracts.size_limit import valid_limit
from . import safe_git
from .platform.dispatch import CLASS_TOO_LARGE, FAILED, ToolOutcome

SETTING = "pr_size_limit_lines"
LIMIT_KEY = SETTING  # in ``run.limits``: the limit the run started with, 0 = none
OVERRIDE_KEY = "pr_size_override"
EVENT_OPENED_ANYWAY = "pr_size_opened_anyway"

# Plan phases: the one that splits an epic into stories and the one that plans a story's work.
PLANNING_OUTPUTS = frozenset({"story_plan", "work_plan"})
CHANGE_PLAN_KEY = "change_plan_reason"  # read by ``octryx.continuation_prompts`` when a phase is entered again


def effective_limit(definition_limit: Any, section: dict[str, Any] | None) -> int:
    # The Workspace's setting overrides the workflow's (0 switches the limit off); without either there is none.
    override = dict(section or {}).get(SETTING)
    if valid_limit(override):
        return override
    return definition_limit if valid_limit(definition_limit) else 0


async def limit_for_start(db: Any, run: WorkflowRun, definition_limit: Any) -> int:
    from ..agent_gateway.policy import load_workspace_policy
    from ..device_contracts.device_runs_keys import device_runs_section

    loaded = await load_workspace_policy(db, run.project_id)
    return effective_limit(definition_limit, device_runs_section(loaded.policy.raw)
                           if loaded.policy is not None else None)


def run_limit(run: WorkflowRun) -> int:
    value = dict(getattr(run, "limits", None) or {}).get(LIMIT_KEY)
    return value if valid_limit(value) else 0


async def changed_lines(local_path: str, base: str, head: str) -> tuple[int, int] | None:
    # Counted as the reviewer reads the change: binary files and lockfiles do not count.
    from .review.evidence import LOCKFILES

    code, out, _err = await safe_git.git(local_path, *safe_git.DIFF, "--no-renames", "--numstat", "-z", base,
                                         head or "HEAD")
    if code != 0:
        return None
    lines = files = 0
    for record in out.split("\0"):
        parts = record.split("\t", 2)
        if len(parts) != 3 or not parts[2]:
            continue
        added, removed, path = parts
        if added == "-" or Path(path).name in LOCKFILES:
            continue
        lines += int(added) + int(removed)
        files += 1
    return lines, files


async def refusal(run: WorkflowRun) -> ToolOutcome | None:
    limit = run_limit(run)
    context = dict(run.context or {})
    local_path = str(context.get("local_path") or "")
    if not limit or not local_path:
        return None
    base, head = str(context.get("base_sha") or ""), str(context.get("head_sha") or "")
    counted = await changed_lines(local_path, base, head) if base else None
    if counted is None:
        return None
    lines, files = counted
    if lines <= limit:
        return None
    override = dict(context.get(OVERRIDE_KEY) or {})
    if override.get("head") == head and int(override.get("lines") or 0) >= lines:
        return None  # a Workspace admin opened exactly this change anyway
    detail = {"lines": lines, "files": files, "limit": limit, "head": head}
    # Shown when a person changes the plan: the re-entered phase learns why it splits the work.
    run.context = {**context, "pr_size": detail, CHANGE_PLAN_KEY: change_plan_reason(detail)}
    return ToolOutcome(FAILED, {"code": "pr_too_large", **detail},
                       f"too large to review: {lines} lines changed in {files} files, the limit is {limit}. "
                       "Split the work into stories (change the plan), or a Workspace admin opens it anyway.",
                       failure_class=CLASS_TOO_LARGE)


async def open_anyway(db: Any, run: WorkflowRun, *, user: User, reason: str, pause: dict[str, Any]) -> dict[str, Any]:
    from ..work_role_model.errors import may_admin_workspace
    from .records import WorkflowRunError, record_event

    if not run.project_id or not await may_admin_workspace(db, user, run.project_id):
        raise WorkflowRunError("workspace_admin_only", "Only a Workspace admin opens a pull request over the size "
                                                       "limit.", 403)
    reason = " ".join(str(reason or "").split())[:500]
    if not reason:
        raise WorkflowRunError("reason_required", "Say why this change is opened as one pull request.", 422)
    detail = dict(dict(run.context or {}).get("pr_size") or {})
    override = {"lines": int(detail.get("lines") or 0), "limit": int(detail.get("limit") or 0),
                "head": str(detail.get("head") or ""), "by": user.id, "reason": reason, "at": utc_now().isoformat()}
    run.context = {key: value for key, value in dict(run.context or {}).items() if key != CHANGE_PLAN_KEY}
    run.context[OVERRIDE_KEY] = override
    record_event(db, run, EVENT_OPENED_ANYWAY, node_id=str(pause.get("action_node_id") or ""), actor_id=user.id,
                 detail={key: override[key] for key in ("lines", "limit", "head", "reason")})
    return override


def change_plan_reason(detail: dict[str, Any]) -> dict[str, Any]:
    return {"from": "pr", "intent": "split the work into smaller stories",
            "reason": f"the change was too large to review as one pull request: {detail.get('lines')} lines "
                      f"changed, the limit is {detail.get('limit')}"}


def brief_line(run: Any, phase: dict[str, Any]) -> str:
    from .run_texts import run_text

    limit = run_limit(run) if run is not None else 0
    if not limit or str(phase.get("output") or "") not in PLANNING_OUTPUTS:
        return ""
    return run_text("brief.pr_size_limit", lines=limit)


__all__ = ["EVENT_OPENED_ANYWAY", "LIMIT_KEY", "OVERRIDE_KEY", "SETTING", "brief_line", "change_plan_reason",
           "changed_lines", "effective_limit", "limit_for_start", "open_anyway", "refusal", "run_limit", "valid_limit"]
