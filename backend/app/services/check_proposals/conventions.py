"""Conventions: a lesson from repeated corrections as one line of the team rules. Approved and enabled, it joins the
code style rules of its repository or Workspace: agent contracts and reviewer checklists get it."""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import CheckProposal, Project
from ...models.runtime.code_intelligence import CodeRepository
from .rules import STATE_APPROVED, CheckProposalRefusedError

KIND = "convention"
SCOPES = ("repository", "workspace")
LANDS_IN = "code_style:{scope}"
PROOF_NOT_APPLICABLE = {"state": "not_applicable"}
MAX_TEXT = 500
MAX_LOADED = 200


def is_convention(draft: dict[str, Any] | None) -> bool:
    return dict(draft or {}).get("kind") == KIND


def _newest_excerpt(signature: dict[str, Any]) -> str:
    occurrences = sorted((item for item in signature.get("occurrences") or [] if isinstance(item, dict)),
                         key=lambda item: str(item.get("at") or ""), reverse=True)
    return next((" ".join(str(item.get("excerpt") or "").split()) for item in occurrences if item.get("excerpt")),
                "")


def convention_text(signature: dict[str, Any]) -> str:
    said = _newest_excerpt(signature) or " ".join(str(signature.get("message") or "").split())
    pattern = str(signature.get("file_pattern") or "").strip()
    return (f"In {pattern}: {said}" if pattern and pattern != "*" else said)[:MAX_TEXT]


def _workspace_wide(repository: Any) -> bool:
    from ..workflow_runs.corrections.store import WORKSPACE_WIDE

    return str(repository or "") == WORKSPACE_WIDE


def drafted(signature: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    runs = int(evidence.get("runs") or 0)
    sources = ", ".join(f"{source} {count}" for source, count in sorted(dict(evidence.get("sources") or {}).items()))
    why = f"Seen {int(evidence.get('repeats') or 0)} times" + (
        f" in {runs} {'run' if runs == 1 else 'runs'}" if runs else "")
    repository = str(signature.get("repository") or "")
    scope = "workspace" if _workspace_wide(repository) else "repository"
    return {"draft": {"kind": KIND, "lands_in": LANDS_IN.format(scope=scope),
                      "rule": {"scope": scope, "repository": repository},
                      "summary": convention_text(signature), "kind_hint": str(signature.get("kind_hint") or "")},
            "message": {"what": " ".join(str(signature.get("message") or "").split())[:600],
                        "why": f"{why} ({sources})." if sources else f"{why}.", "instead": ""}}


def kept(draft: dict[str, Any], message: dict[str, Any]) -> dict[str, Any] | None:
    if is_convention(draft):
        return {"draft": draft, "message": message}
    return draft.get("convention") if isinstance(draft.get("convention"), dict) else None


def restored(draft: dict[str, Any], problem: str = "") -> tuple[dict[str, Any], dict[str, Any]] | None:
    convention = draft.get("convention") if isinstance(draft.get("convention"), dict) else None
    if convention is None or not is_convention(convention.get("draft")):
        return None
    back = {key: item for key, item in dict(convention["draft"]).items() if key != "check_problem"}
    return {**back, **({"check_problem": problem[:300]} if problem else {})}, dict(convention.get("message") or {})


def edited_rule(current: dict[str, Any], rule: Any) -> dict[str, Any]:
    scope = rule.get("scope") if isinstance(rule, dict) else None
    if scope not in SCOPES:
        raise CheckProposalRefusedError("invalid_scope", "A convention applies to its repository or to the whole "
                                        "Workspace; instead choose one of those.", 422)
    if scope == "repository" and _workspace_wide(dict(current.get("rule") or {}).get("repository")):
        raise CheckProposalRefusedError("invalid_scope", "This lesson comes from a session outside any repository; "
                                        "instead keep it for the whole Workspace.", 422)
    return {**dict(current.get("rule") or {}), "scope": scope}


def incomplete(draft: dict[str, Any]) -> CheckProposalRefusedError | None:
    if not str(draft.get("summary") or "").strip():
        return CheckProposalRefusedError("draft_incomplete", "The convention has no text; instead write the rule the "
                                         "agents and reviewers follow.")
    return None


def _repository_path(value: str) -> str:
    from ..workflow_runs.platform.repo_ref import PROVIDERS

    text = str(value or "").strip()
    provider, separator, rest = text.partition(":")
    if separator and provider.lower() in PROVIDERS:
        text = rest
    return text.strip().strip("/").lower()


def same_repository(record: CodeRepository | None, repository: str) -> bool:
    from ..workflow_runs.platform.repo_ref import record_path

    wanted = _repository_path(repository)
    return record is not None and bool(wanted) and record_path(record.name) in {wanted, wanted.rsplit("/", 1)[-1]}


def _bounded(lines: list[str]) -> list[str]:
    from ..code_style.schema_values import MAX_TEXT as MAX_RULES_TEXT

    kept: list[str] = []
    used = 0
    for line in lines:
        if used + len(line) + 1 > MAX_RULES_TEXT:
            left = len(lines) - len(kept)
            return [*kept, f"- ({left} older approved {'convention is' if left == 1 else 'conventions are'} left out: "
                    f"the team rules keep {MAX_RULES_TEXT} characters per level)"]
        kept.append(line)
        used += len(line) + 1
    return kept


async def approved_lines(db: AsyncSession, project: Project | None,
                         record: CodeRepository | None) -> tuple[list[str], list[str]]:
    from ..workflow_runs.platform.repo_ref import record_path

    if project is None:
        return [], []
    scope = CheckProposal.draft[("rule", "scope")].as_string()
    wanted = [scope == "workspace"]
    if record is not None and (name := record_path(record.name).rsplit("/", 1)[-1]):
        wanted.append(and_(scope == "repository",
                           CheckProposal.draft[("rule", "repository")].as_string().ilike(f"%{name}")))
    rows = (await db.execute(select(CheckProposal).where(
        CheckProposal.workspace_id == project.id, CheckProposal.state == STATE_APPROVED,
        CheckProposal.enabled.is_(True), CheckProposal.draft["kind"].as_string() == KIND, or_(*wanted),
    ).order_by(CheckProposal.created_at.desc()).limit(MAX_LOADED))).scalars()
    workspace: list[str] = []
    repository: list[str] = []
    for row in rows:
        draft = dict(row.draft or {})
        text = " ".join(str(draft.get("summary") or "").split())
        rule = dict(draft.get("rule") or {})
        if not text:
            continue
        if rule.get("scope") == "workspace":
            workspace.append(f"- {text}")
        elif same_repository(record, str(rule.get("repository") or "")):
            repository.append(f"- {text}")
    return _bounded(workspace), _bounded(repository)


__all__ = ["KIND", "LANDS_IN", "PROOF_NOT_APPLICABLE", "SCOPES", "approved_lines", "convention_text", "drafted",
           "edited_rule", "incomplete", "is_convention", "kept", "restored", "same_repository"]
