"""The reviewed commit's CI results as findings (a red check is a finding)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ..repository_identity import parse_repository
from ..workflow_runs.platform.dispatch import dispatch_tool
from .providers import BOTS, CI_TOOLS, NO_PROVIDER

CI_FILE = "(CI)"
_OWN = frozenset({"octryx/review", "octryx-review", "octryx review"})


@dataclass(slots=True)
class CiResult:
    findings: list[dict[str, Any]] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    unread: str = ""  # why the CI could not be read ('' when it was)


def short(text: str, limit: int = 160) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…"


def ci_findings(provider: str, answer: dict[str, Any]) -> CiResult:
    bot = BOTS.get(provider)
    if bot is None:
        return CiResult(unread=NO_PROVIDER)
    result = CiResult(unread=short(str(answer.get("check_runs_unread") or "")))
    for check in bot.checks(answer):
        name = str(check.get("name") or "")
        if not name or name.lower() in _OWN or str(check.get("key") or "").lower() in _OWN:
            continue
        if check.get("state") == "pending":
            result.pending.append(name)
        elif check.get("state") == "failure":
            detail = str(check.get("description") or "").strip()
            link = str(check.get("url") or "").strip()
            fix = (f"The CI check '{name}' failed on this commit" + (f": {detail}" if detail else "") + "."
                   + (f" {link}" if link else "") + " Fix what it reports before merging.")
            result.findings.append({"severity": "high", "file": CI_FILE, "line": 1, "fix": fix,
                                    "id": f"CI{len(result.findings) + 1}", "source": "ci"})
    return result


async def read_ci(db: AsyncSession, run: WorkflowRun, commit: str) -> CiResult:
    ref = parse_repository(run.repository)
    if ref is None or ref.provider not in CI_TOOLS or not commit:
        return CiResult(unread=NO_PROVIDER)
    outcome = await dispatch_tool(db, run, CI_TOOLS[ref.provider], {**ref.args(), "commit": commit},
                                  capability_class="read_only")
    if not outcome.ok:
        return CiResult(unread=short(outcome.reason) or "the CI results could not be read")
    return ci_findings(ref.provider, outcome.result)


__all__ = ["CI_FILE", "CiResult", "ci_findings", "read_ci"]
