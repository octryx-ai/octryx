"""A child session started with ``paths`` changes only those files: in every permission mode, on both engines."""

from __future__ import annotations

import posixpath
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ..agent_gateway.capability import FILE_MUTATION_TOOLS, PLATFORM_MCP_TOOL_PREFIX, READ_TOOLS
from ..agent_gateway.command_strict import strict_argv
from ..agent_gateway.tool_check import DECISION_DENY, ToolDecision, candidate_paths, shell_command
from ..gateway_contract.agent import STATE_DENIED
from ..session_contracts.child_tasks import child_task

REASON_PATH = "child_path_outside"
REASON_SHELL = "child_shell_scoped"
REASON_TOOL = "child_tool_scoped"
# Sent by the launcher for a file write: where it lands once symlinks are resolved, relative to the work folder.
RESOLVED_PATH_KEY = "octryx_resolved_path"


async def child_scope_decision(db: AsyncSession, *, session: Session, policy: Any,
                               hook_input: dict[str, Any]) -> ToolDecision | None:
    # An allowlist: reads and the platform's own tools pass, file writes by path, shells by command, nothing else.
    from ..agent_gateway.job_mode import gateway_job  # noqa: PLC0415

    tool = str(hook_input.get("tool_name") or "")
    if tool in READ_TOOLS or tool.startswith(PLATFORM_MCP_TOOL_PREFIX):
        return None
    job = await gateway_job(db, session)
    child = await db.get(Session, job.session_id) if job is not None else None
    patterns = [str(path) for path in (child_task(child) or {}).get("paths") or []]
    if not patterns:
        return None
    tool_input = hook_input.get("tool_input") if isinstance(hook_input.get("tool_input"), dict) else {}
    command = shell_command(tool, tool_input)
    if command is not None:
        return await _shell_decision(db, session, policy, command, patterns)
    if tool not in FILE_MUTATION_TOOLS:
        return _deny(REASON_TOOL, f"This child session may change only files matching {', '.join(patterns)}: it "
                                  f"uses the file tools and a shell that reads, not {tool[:80] or 'this tool'}.")
    resolved = hook_input.get(RESOLVED_PATH_KEY)
    names = _written_names(tool_input, str(hook_input.get("cwd") or ""), str(job.folder or ""), resolved)
    # Without the launcher's word where the write lands, a symlink could lead out: no write.
    if isinstance(resolved, str) and resolved and names and all(_matches(name, patterns) for name in names):
        return None
    shown = names[0] if names else str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    return _deny(REASON_PATH, f"This child session may change only files matching {', '.join(patterns)}; "
                              f"'{shown}' is not one of them.")


def _written_names(tool_input: dict[str, Any], cwd: str, folder: str, resolved: Any) -> list[str]:
    # The path as named and, from the launcher, as it resolves: both must lie in the scope.
    raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    absolute = candidate_paths(raw, cwd or folder)[-1:] if raw else []
    if not absolute or not folder.startswith("/"):
        return []
    named = posixpath.relpath(posixpath.normpath(absolute[0]), posixpath.normpath(folder))
    return [named] + ([resolved] if isinstance(resolved, str) and resolved else [])


def _matches(name: str, patterns: list[str]) -> bool:
    from ..workflow_runs.protected_paths import path_matches  # noqa: PLC0415

    if name == ".." or name.startswith(("../", "/")):
        return False
    return any(path_matches(name, pattern) for pattern in patterns)


async def _shell_decision(db: AsyncSession, session: Session, policy: Any, command: str,
                          patterns: list[str]) -> ToolDecision | None:
    # A shell write cannot be checked by path: the shell reads and runs the Workspace's tests, like a phase's strict
    # shell.
    from ..exec_policy import get_effective_exec_policy_config  # noqa: PLC0415
    from ..workflow_runs.octryx.hooks import test_prefixes  # noqa: PLC0415
    from ..workflow_runs.octryx.pytest_args import test_command  # noqa: PLC0415
    from ..workflow_runs.octryx.read_only_commands import read_only  # noqa: PLC0415
    from ..workflow_runs.octryx.shell_rules import workspace_reads  # noqa: PLC0415

    segments = strict_argv(command)
    exec_config = await get_effective_exec_policy_config(db, project_id=session.project_id)
    prefixes = test_prefixes(policy)
    if segments is not None and all(read_only(segment) or workspace_reads(segment, exec_config)
                                    or test_command(segment, prefixes) for segment in segments):
        return None
    return _deny(REASON_SHELL, "This child session changes files only with the file tools, inside "
                               f"{', '.join(patterns)}: its shell reads and runs the Workspace's tests, nothing else.")


def _deny(reason: str, message: str) -> ToolDecision:
    return ToolDecision(DECISION_DENY, STATE_DENIED, reason, reason.replace("_", "-"), message)


__all__ = ["REASON_PATH", "REASON_SHELL", "REASON_TOOL", "RESOLVED_PATH_KEY", "child_scope_decision"]
