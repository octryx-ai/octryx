"""A review attempt's bookkeeping: claiming a waiting run, retryable outcomes, usage, shallow reviews, findings."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ....time_utils import ensure_utc, utc_now
from ..records import WorkflowRunError, lock_run
from ..states import STATUS_WAITING, WAITING_REVIEW
from .model import DISPATCH_OWNER

# A review takes well under a minute; an attempt older than this died with its process.
STALE_ATTEMPT_MINUTES = 6


def _waiting(run: WorkflowRun) -> dict[str, Any]:
    return dict(dict(run.node_state or {}).get("waiting") or {})


RETRYABLE_NO_DECISION = ("model_unavailable", "invalid_verdict")


def _retryable(reason: str) -> bool:
    return any(reason == code or reason.startswith(f"{code}:") for code in RETRYABLE_NO_DECISION)


def _due(run: WorkflowRun, now: Any) -> bool:
    if run.status != STATUS_WAITING or run.waiting_kind != WAITING_REVIEW:
        return False
    retry_at = _waiting(run).get("retry_at")
    if retry_at and ensure_utc(now) < ensure_utc(_parse(retry_at)):
        return False
    started = _waiting(run).get("started_at")
    return not started or ensure_utc(now) - ensure_utc(_parse(started)) >= timedelta(minutes=STALE_ATTEMPT_MINUTES)


def _parse(value: Any):
    from datetime import datetime

    return datetime.fromisoformat(str(value))


async def _claim_attempt(db: AsyncSession, run: WorkflowRun) -> str | None:
    try:
        run = await lock_run(db, run)
    except WorkflowRunError:
        return None
    if not _due(run, utc_now()):
        return None
    attempt = uuid.uuid4().hex
    run.node_state = {**dict(run.node_state or {}), "waiting": {
        **_waiting(run), "attempt": attempt, "started_at": utc_now().isoformat()}}
    await db.commit()
    return attempt


async def record_review_usage(db: AsyncSession, run: WorkflowRun, usage: Any, attempt: str | None = None) -> None:
    # Without a claimed attempt (an answer outside the review node) the call is recorded under its own id.
    from ..model_usage import record_run_model_usage

    await record_run_model_usage(db, run, usage, request_id=f"{DISPATCH_OWNER}:{attempt or uuid.uuid4().hex}",
                                 owner=DISPATCH_OWNER, role="review")


# Every verdict's findings stay with its event, bounded, so earlier rounds can still be judged.
MAX_KEPT_FINDINGS = 80
MAX_KEPT_TEXT = 600


async def shallow_review(db: AsyncSession, verdict: Any, usage: Any, diff_lines: int) -> dict[str, Any] | None:
    from ...agent_gateway.review_keys import SHALLOW_DEFAULTS, ReviewPolicyError
    from .choice import installation_defaults

    try:
        limits = {**SHALLOW_DEFAULTS, **dict((await installation_defaults(db)).get("shallow") or {})}
    except ReviewPolicyError:
        limits = dict(SHALLOW_DEFAULTS)
    if not limits["min_diff_lines"] or diff_lines < limits["min_diff_lines"]:
        return None
    findings = len(getattr(verdict, "findings", ()) or ())
    tokens = int(getattr(usage, "tokens_out", 0) or 0)
    if not tokens:  # a usage without its output count: the verdict's own words, about 4 characters a token
        tokens = len(" ".join([str(getattr(verdict, "summary", "") or "")] + [
            str(getattr(item, "fix", "")) for item in getattr(verdict, "findings", ()) or ()])) // 4
    short = [name for name, low in (("findings", findings < limits["min_findings"]),
                                    ("rationale_tokens", tokens < limits["min_rationale_tokens"])) if low]
    if not short:
        return None
    return {"diff_lines": diff_lines, "findings": findings, "rationale_tokens": tokens, "below": short,
            "limits": limits, "model": str(getattr(usage, "model", "") or "")}


def kept_findings(findings: object) -> list[dict[str, object]]:
    kept: list[dict[str, object]] = []
    for item in list(findings or [])[:MAX_KEPT_FINDINGS] if isinstance(findings, list) else []:
        if not isinstance(item, dict):
            continue
        kept.append({key: (str(value)[:MAX_KEPT_TEXT] if isinstance(value, str) else value)
                     for key, value in item.items()
                     if key in ("id", "severity", "file", "line", "fix", "title", "field_or_claim_id", "status")
                     and (value is None or isinstance(value, str | int | float | bool))})
    return kept
