"""Write tools for Engineering Knowledge Pack drafts: open one, add items, submit it for review."""

from __future__ import annotations

from typing import Any

from ...services.engineering_knowledge.pack_access import PackAccessError
from ...services.engineering_knowledge.pack_draft_items import PackItemInput, pack_item_content_error, save_pack_item
from ...services.engineering_knowledge.pack_drafts import PackDraftRequest, open_pack_draft
from ...services.engineering_knowledge.pack_evidence import parse_evidence_fact_ids
from ...services.engineering_knowledge.pack_submission import submit_pack_draft
from ..context import ToolContext
from ._engineering_pack_actor import changing_pack_actor
from ._engineering_tool_params import bounded_int, text_param


class CreatePackDraftTool:
    name = "pack_draft_create"
    description = (
        "Create an Engineering Knowledge Pack draft (status=draft) or reuse your own matching one. "
        "Call this after you have decided what stack and versions the pack should cover. "
        "Returns pack_key and pack_version_id — use those in subsequent pack_draft_add_item calls."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        request = PackDraftRequest(
            pack_name=text_param(params, "pack_name"),
            stack_key=text_param(params, "stack_key"),
            description=text_param(params, "description"),
            source_versions=dict(params.get("source_versions") or {}),
            target_versions=dict(params.get("target_versions") or {}),
            research_sources=[entry for entry in (params.get("research_sources") or []) if isinstance(entry, dict)],
        )
        if not request.pack_name or not request.stack_key:
            return {"error": "pack_name and stack_key are required"}
        try:
            return await open_pack_draft(context.db, await changing_pack_actor(context), request)
        except PackAccessError as refusal:
            return refusal.as_payload()

    def is_read_only(self) -> bool:
        return False

    def is_concurrency_safe(self) -> bool:
        return False

    def is_enabled(self) -> bool:
        return True


class AddPackItemTool:
    name = "pack_draft_add_item"
    description = (
        "Add a knowledge item to your own Engineering Knowledge Pack draft. "
        "The agent writes the content directly from its research — no URL fetching happens here. "
        "Cite the archived evidence behind it with evidence_fact_ids. "
        "Call once per distinct knowledge topic (migration step, breaking change, config key, etc.)."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        identifier = text_param(params, "pack_version_id")
        try:
            evidence_fact_ids = parse_evidence_fact_ids(params.get("evidence_fact_ids"))
        except PackAccessError as refusal:
            return refusal.as_payload()
        entry = PackItemInput(
            item_key=text_param(params, "item_key"),
            title=text_param(params, "title"),
            content=text_param(params, "content"),
            summary=text_param(params, "summary"),
            source_uri=text_param(params, "source_uri"),
            trust_tier=text_param(params, "trust_tier", "official"),
            tags=list(params.get("tags") or []),
            triggers=list(params.get("triggers") or []),
            version_scope=dict(params.get("version_scope") or {}),
            retrieval_priority=text_param(params, "retrieval_priority", "normal"),
            retrieval_rank=bounded_int(params.get("retrieval_rank"), default=100, minimum=1, maximum=9999),
            evidence_fact_ids=evidence_fact_ids,
        )
        if not identifier or not entry.item_key or not entry.title or not entry.content:
            return {"error": "pack_version_id, item_key, title, and content are required"}
        content_error = pack_item_content_error(entry.content)
        if content_error:
            return {"error": content_error}
        try:
            actor = await changing_pack_actor(context)
            return await save_pack_item(context.db, actor, identifier=identifier, entry=entry)
        except PackAccessError as refusal:
            return refusal.as_payload()

    def is_read_only(self) -> bool:
        return False

    def is_concurrency_safe(self) -> bool:
        return False

    def is_enabled(self) -> bool:
        return True


class FinalizePackDraftTool:
    name = "pack_draft_finalize"
    description = (
        "Finalize your own Engineering Knowledge Pack draft: run quality gates and submit it for human review "
        "(status → pending_review). The pack is NOT published automatically."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        identifier = text_param(params, "pack_version_id") or text_param(params, "pack_key")
        if not identifier:
            return {"error": "pack_version_id or pack_key is required"}
        try:
            return await submit_pack_draft(
                context.db,
                await changing_pack_actor(context),
                identifier=identifier,
                minimum_items=bounded_int(params.get("minimum_items"), default=5, minimum=1, maximum=50),
                notes=text_param(params, "notes"),
            )
        except PackAccessError as refusal:
            return refusal.as_payload()

    def is_read_only(self) -> bool:
        return False

    def is_concurrency_safe(self) -> bool:
        return False

    def is_enabled(self) -> bool:
        return True


__all__ = ["AddPackItemTool", "CreatePackDraftTool", "FinalizePackDraftTool"]
