"""What an MCP workflow run tool answers its calling session: refusals and the run contract it sees."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypedDict

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Session, User, WorkflowRun
from .workflow_runs.octryx.compact_view import compact
from .workflow_runs.octryx.contract import run_contract
from .workflow_runs.records import WorkflowRunError


class RunToolRefusal(TypedDict):
    state: str
    reason: str
    message: str


def launcher_required() -> RunToolRefusal:
    return {"state": "needs_configuration", "reason": "octryx_session_required",
            "message": "A workflow run binds to an octryx-claude session; start one with octryx-claude."}


def run_refusal(error: WorkflowRunError) -> RunToolRefusal:
    state = error.state or ("denied" if error.status_code in (401, 403) else "not_found"
                            if error.status_code == 404 else "invalid_request")
    return {"state": state, "reason": error.code, "message": str(error)}


@dataclass(frozen=True, slots=True)
class RunView:
    user: User
    session: Session | None

    async def contract(self, db: AsyncSession, run: WorkflowRun) -> dict[str, Any]:
        # Without the session these tools miss the item's phase, and every submit would be refused
        # ``outside_phase_tools``.
        return await run_contract(db, run, principal=self.user, session=self.session)

    async def status(self, db: AsyncSession, run: WorkflowRun, *, detail: bool) -> dict[str, Any]:
        contract = await self.contract(db, run)
        return contract if detail else compact(contract)


__all__ = ["RunToolRefusal", "RunView", "launcher_required", "run_refusal"]
