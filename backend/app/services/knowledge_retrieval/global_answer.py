"""The model-written answer of a global retrieval, from the cited passages of that one read."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from ..content_fencing.untrusted import untrusted_section
from ..error_facts import error_text
from ..knowledge_graph import ROLE_SUMMARIZE, build_generate_fn
from ..knowledge_graph.llm_runtime import KnowledgeLLMUnavailableError


class PromptRenderer(Protocol):
    async def __call__(
        self, db: AsyncSession, key: str, /, *, workspace_id: str | None, **variables: object
    ) -> str: ...


async def synthesize_global_answer(
    db: AsyncSession, query: str, *, project_ids: list[str], workspace_id: str | None,
    evidence: Sequence[Mapping[str, Any]], render_prompt: PromptRenderer,
) -> dict[str, Any]:
    # The result fields to add: the answer, or why there is none. Without evidence only the model admission is checked.
    try:
        generate = await build_generate_fn(
            db, project_ids=project_ids, role=ROLE_SUMMARIZE, max_tokens=900, require_role_match=True
        )
        if not evidence:
            return {}
        lines = "\n".join(f"[{hit['cite_as']}] {hit['text']}" for hit in evidence)
        prompt = await render_prompt(
            db, "knowledge.graph.global_answer", workspace_id=workspace_id, query=query[:500],
            report_lines=untrusted_section("evidence", lines[:8000], source="Workspace evidence"),
        )
        return {"global_answer": str(await generate(prompt) or "").strip() or None}
    except KnowledgeLLMUnavailableError as exc:
        admission = exc.to_result()
        if admission:
            return {"global_answer_admission": admission, "global_answer_error": exc.state_reason}
        return {"global_answer_error": f"{type(exc).__name__}: {exc}"}
    except Exception as exc:  # noqa: BLE001 - synthesis is best-effort
        return {"global_answer_error": error_text("global_synthesis_failed", exc)}


__all__ = ["PromptRenderer", "synthesize_global_answer"]
