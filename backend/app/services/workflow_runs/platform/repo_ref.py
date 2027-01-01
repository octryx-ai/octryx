"""The run's repository on its provider: its record, the branch name, reviewers and commit trailers."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import CodeRepository, WorkflowRun
from ....models.runtime.secure_work import WorkItem
from ...repository_identity import SNAPSHOT_PROVIDER, RepoRef, record_path
from ...source_control.branch_naming import render_branch
from .dispatch import CLASS_NOT_CONFIGURED, FAILED, ToolOutcome
from .pr_reviewers import REQUESTER_IS_AUTHOR, PrReviewers, requester_reviewer
from .scm_provider import repository_forms, scm_provider, step_tools

# Git's empty tree: the base of a run on a repository without any commit (the whole first commit is its change).
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
REPOSITORY_EMPTY_KEY = "repository_empty"
TOOLS = step_tools()
MAX_SLUG = 40


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:MAX_SLUG].strip("-") or "change"


async def _record(db: AsyncSession, run: WorkflowRun, ref: RepoRef) -> CodeRepository | None:
    if not run.project_id:
        return None
    rows = (await db.execute(select(CodeRepository).where(
        CodeRepository.project_id == run.project_id, CodeRepository.provider.in_((ref.provider, SNAPSHOT_PROVIDER)),
        CodeRepository.is_active.is_(True),
    ))).scalars().all()
    wanted = {ref.path.lower(), ref.name.lower()}
    matches = [row for row in rows if record_path(row.name) in wanted]
    # a Workspace repository registered from the knowledge snapshot (provider ``knowledge_snapshot``,
    # named by its path there, ``record_path``) carries the coding setup; the provider's own record wins.
    return next((row for row in matches if row.provider == ref.provider), matches[0] if matches else None)


def _setup(record: CodeRepository | None) -> dict[str, Any]:
    stored = dict(record.config_json or {}).get("coding_setup") if record is not None else None
    return dict(stored) if isinstance(stored, dict) else {}


def ai_trailers(run: WorkflowRun, item: WorkItem | None, used_models: list[str] | None = None) -> str:
    context = dict(run.context or {})
    target = context.get("runtime_target") if isinstance(context.get("runtime_target"), dict) else {}
    models = [_trailer_value(name) for name in used_models or []]
    models = list(dict.fromkeys(name for name in models if name)) or [
        _trailer_value(str(target.get("model") or context.get("model") or "unknown"))]
    key = re.sub(r"[^A-Za-z0-9._-]", "", work_key(run, item) or str(run.id or ""))[:40]
    return "\n".join([f"AI-Generated-By-octryx: {model}" for model in models]
                     + ([f"Octryx-Run: {key}"] if key else []))


def _trailer_value(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._:/-]", "", str(model or ""))[:80]


async def run_models(db: AsyncSession, run: WorkflowRun) -> list[str]:
    from ....models import TurnTrace, UsageEvent, WorkflowRunSession

    sessions = select(WorkflowRunSession.session_id).where(WorkflowRunSession.run_id == run.id)
    rows = []
    for table in (TurnTrace, UsageEvent):
        rows += (await db.execute(select(table.model, table.created_at).where(
            table.session_id.in_(sessions), table.model.is_not(None), table.model != ""))).all()
    seen = sorted(rows, key=lambda row: (row[1] is None, row[1] or 0))
    return list(dict.fromkeys(str(model).strip() for model, _ in seen if str(model).strip()))


def work_key(run: WorkflowRun, item: WorkItem | None) -> str:
    key = str(run.ticket_key or "").strip()
    if not key and item is not None and str(item.source_type or "").lower() == "platform":
        key = str(item.source_key or "").strip()
    return key


async def branch_name(db: AsyncSession, run: WorkflowRun, ref: RepoRef, branch_type: str) -> str:
    item = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    key = work_key(run, item)
    rule = str(_setup(await _record(db, run, ref)).get("branch_naming_rule") or "")
    return render_branch(rule, branch_type=branch_type, key=key, slug=slugify(item.title if item is not None
                                                                                else run.title))


def _no_repository(run: WorkflowRun) -> ToolOutcome:
    forms = " or ".join(repository_forms()) or "a repository of an installed provider"
    return ToolOutcome(FAILED, reason=f"the run's repository '{run.repository or ''}' is not {forms}")


def repository_refusal(run: WorkflowRun, ref: RepoRef | None) -> ToolOutcome | None:
    if ref is None:
        return _no_repository(run)
    if scm_provider(ref.provider) is None:
        return ToolOutcome(FAILED, reason="the run's repository provider is not installed",
                           failure_class=CLASS_NOT_CONFIGURED)
    return None


def _not_found(outcome: ToolOutcome) -> bool:
    text = f"{outcome.reason} {outcome.result}".lower()
    return "404" in text or "not found" in text or "does not exist" in text


async def reviewers_for(db: AsyncSession, run: WorkflowRun, ref: RepoRef) -> PrReviewers:
    requester, platform_key, unresolved = await requester_reviewer(db, run, ref)
    is_author = unresolved == REQUESTER_IS_AUTHOR
    owners = [str(name) for name in _setup(await _record(db, run, ref)).get("owners") or [] if str(name).strip()]
    return PrReviewers(requester, tuple(name for name in dict.fromkeys(owners) if name != requester), platform_key,
                       "" if is_author else unresolved, is_author)
