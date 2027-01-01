"""SessionEnd for a governed client session (``POST sessions/finalize``)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, UsageEvent
from ...time_utils import utc_now
from ..agent_gateway.identity import GatewayIdentity
from ..agent_gateway.session_lapse import END_REASON_KEY, OUTCOME_UNCONFIRMED
from ..gateway_contract.agent import SESSION_KEY_METADATA
from ..redaction_policy import redact_secret_text
from ..workflow_runs.corrections import session_refusals

STATE_FINALIZED = "finalized"
REASON_SESSION_FINALIZED = "session_finalized"

CLIENT_SESSION_PREFIX = "octryx-claude-"
MAX_SUMMARY_CHARS = 8000
MAX_DIGEST_CHARS = 80_000
MAX_REF_CHARS = 300
MAX_MODELS = 20
OUTCOMES = {"process_exit": "completed", "process_error": "failed", "cancelled": "cancelled"}

_GRAPH_COUNTERS = ("chunks_indexed", "graph_entities", "graph_relations")

# Turns the ended session into knowledge; the route names it (``mcp_external_session.persist_session_knowledge``).
PersistKnowledge = Callable[..., Awaitable[dict[str, Any]]]


@dataclass(frozen=True, slots=True)
class FinalizeInput:
    summary: str
    transcript_digest: str
    workspace_ref: str
    claude_session_id: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> FinalizeInput:
        def text(key: str, limit: int) -> str:
            value = body.get(key)
            return redact_secret_text(value, max_chars=limit) if isinstance(value, str) else ""

        return cls(
            summary=text("summary", MAX_SUMMARY_CHARS),
            transcript_digest=text("transcript_digest", MAX_DIGEST_CHARS),
            workspace_ref=text("workspace_ref", MAX_REF_CHARS),
            claude_session_id=text("claude_session_id", MAX_REF_CHARS),
        )


def _graph_state(graph: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(graph, dict):
        return None
    state: dict[str, Any] = {key: int(graph.get(key) or 0) for key in _GRAPH_COUNTERS}
    extraction = graph.get("extraction")
    state["extraction"] = extraction if extraction in {"completed", "unavailable", "failed", "skipped"} else "unknown"
    return state


def _work_item_state(work_item_key: str, link: dict[str, Any] | None) -> str:
    if not work_item_key:
        return "not_requested"
    if not isinstance(link, dict):
        return "not_linked"
    if "error" in link:
        return "not_found" if str(link["error"]).startswith("work item not found") else "failed"
    return "linked"


async def _session_models(db: AsyncSession, session_id: str) -> list[str]:
    rows = await db.execute(
        select(UsageEvent.model).where(UsageEvent.session_id == session_id).distinct().limit(MAX_MODELS)
    )
    return [str(model) for model in rows.scalars().all() if model]


def _record_outcome(metadata: dict[str, Any], reason: object) -> str:
    # Only the launcher knows how the process ended; the SessionEnd hook's reasons say nothing about success.
    # The first outcome the launcher reports stands: a late or repeated finalization never replaces it.
    if metadata.get(END_REASON_KEY) not in OUTCOMES:
        metadata.pop(END_REASON_KEY, None)
        if isinstance(reason, str) and reason in OUTCOMES:
            metadata[END_REASON_KEY] = reason
    return OUTCOMES.get(str(metadata.get(END_REASON_KEY)), OUTCOME_UNCONFIRMED)


async def finalize_gateway_session(
    db: AsyncSession,
    *,
    session: Session,
    identity: GatewayIdentity,
    body: dict[str, Any],
    persist_knowledge: PersistKnowledge,
) -> dict[str, Any]:
    data = FinalizeInput.from_body(body)
    metadata = dict(session.metadata_ or {})
    # Its own prefix: a CLI watcher ingesting the same Claude Code session never replaces this one.
    client_session_id = f"{CLIENT_SESSION_PREFIX}{metadata.get(SESSION_KEY_METADATA) or identity.session_key}"
    work_item_key = identity.work_item_key or str(metadata.get("work_item_key") or "")
    if data.summary:
        metadata["summary"] = data.summary
    metadata.update(
        {
            "client_session_id": client_session_id,
            "claude_session_id": data.claude_session_id or metadata.get("claude_session_id"),
            "workspace_ref": data.workspace_ref or metadata.get("workspace_ref"),
            "finalized_at": utc_now().isoformat(),
        }
    )
    session.status = _record_outcome(metadata, body.get(END_REASON_KEY))
    session.metadata_ = metadata
    session.ended_at = utc_now()
    await db.flush()

    knowledge = await persist_knowledge(
        db,
        user=identity.user,
        project_id=identity.workspace_id,
        platform_session_id=session.id,
        client_session_id=client_session_id,
        summary=data.summary,
        digest=data.transcript_digest,
        workspace_ref=data.workspace_ref,
        models=await _session_models(db, session.id),
        work_item_key=work_item_key,
    )
    await session_refusals(db, identity.workspace_id, session.id)
    await db.commit()
    return {
        "state": STATE_FINALIZED,
        "reason": REASON_SESSION_FINALIZED,
        "outcome": session.status,
        "external_session_id": session.id,
        "knowledge_graph": _graph_state(knowledge["knowledge_graph"]),
        "work_item_link": _work_item_state(work_item_key, knowledge["work_item_link"]),
    }


__all__ = ["CLIENT_SESSION_PREFIX", "STATE_FINALIZED", "FinalizeInput", "finalize_gateway_session"]
