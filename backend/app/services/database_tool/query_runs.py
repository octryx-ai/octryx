from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.context import ToolContext

from ...models import DatabaseQueryTool, DatabaseQueryToolRun, User
from ...time_utils import utc_now
from ..tool_run_redaction import MAX_AUDIT_ROWS
from ..tool_run_redaction import redacted_audit_value as safe_database_query_audit_value
from ..tool_run_redaction import redacted_run_error as sanitize_database_query_tool_error
from .runtime_policy import database_runtime_profile


def classify_database_query_exception(exc: Exception) -> tuple[str, bool]:
    text = str(exc).lower()
    if any(marker in text for marker in ["permission", "forbidden", "unauthorized", "authorization", "privilege"]):
        return "provider_auth_failed", False
    configuration_markers = ["not found", "unknown database", "no such file", "invalid dsn", "does not exist"]
    if any(marker in text for marker in configuration_markers):
        return "configuration_failed", False
    if any(marker in text for marker in ["timeout", "temporarily", "connection refused", "connection reset"]):
        return "provider_retryable_failure", True
    return "query_execution_failed", True


async def create_database_query_tool_run(
    db: AsyncSession,
    *,
    tool: DatabaseQueryTool,
    context: ToolContext,
    params: dict[str, Any],
    applied_rls_rules: list[str],
) -> DatabaseQueryToolRun:
    # The run records a refusal for an unknown context user too, so its actor is kept only when that user exists.
    actor = context.user_id if context.user_id and await db.get(User, context.user_id) is not None else None
    run = DatabaseQueryToolRun(
        query_tool_id=tool.id,
        connector_id=tool.connector.id,
        project_id=tool.project_id or tool.connector.project_id,
        tool_name=tool.tool_name,
        connector_name=tool.connector.name,
        db_type=tool.connector.db_type,
        actor_user_id=actor,
        session_id=context.session_id,
        status="running",
        max_rows=max(1, min(int(tool.max_rows or 100), 10000)),
        applied_rls_rules=list(applied_rls_rules or []),
        parameters_json=safe_database_query_audit_value(params or {}),
        evidence_json={
            "runtime_profile": database_runtime_profile(tool.connector.db_type),
            "rls_rule_count": len(applied_rls_rules or []),
            "context_project_count": len(context.project_ids or []),
            "context_role_count": len(context.roles or []),
            **({} if actor or not context.user_id else {"context_user_unknown": True}),
        },
    )
    db.add(run)
    await db.flush()
    return run


async def complete_database_query_tool_run(
    db: AsyncSession,
    *,
    run: DatabaseQueryToolRun,
    rows: list[dict[str, Any]],
) -> None:
    now = utc_now()
    run.status = "succeeded"
    run.failure_category = None
    run.retryable = False
    run.error = None
    run.completed_at = now
    run.duration_ms = _duration_ms(run.started_at, now)
    run.row_count = len(rows)
    run.evidence_json = {
        **dict(run.evidence_json or {}),
        "row_count": len(rows),
        "row_preview": bounded_row_preview(rows),
        "row_preview_count": min(len(rows), MAX_AUDIT_ROWS),
        "row_preview_truncated": len(rows) > MAX_AUDIT_ROWS,
    }
    await db.flush()


async def fail_database_query_tool_run(
    db: AsyncSession,
    *,
    run: DatabaseQueryToolRun,
    message: Any,
    category: str,
    retryable: bool,
) -> None:
    now = utc_now()
    run.status = "failed"
    run.failure_category = category
    run.retryable = bool(retryable)
    run.error = sanitize_database_query_tool_error(message)
    run.completed_at = now
    run.duration_ms = _duration_ms(run.started_at, now)
    run.evidence_json = {
        **dict(run.evidence_json or {}),
        "failure_category": category,
        "retryable": bool(retryable),
    }
    await db.flush()


def query_run_result_metadata(run: DatabaseQueryToolRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "status": run.status,
        "failure_category": run.failure_category,
        "retryable": bool(run.retryable),
        "row_count": int(run.row_count or 0),
    }


def bounded_row_preview(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [safe_database_query_audit_value(row) for row in rows[:MAX_AUDIT_ROWS]]


def _duration_ms(started_at: datetime | None, completed_at: datetime) -> int | None:
    if started_at is None:
        return None
    return max(0, int((completed_at - started_at).total_seconds() * 1000))
