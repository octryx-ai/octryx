"""Tools that build, search and load Engineering Knowledge Packs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...services.engineering_knowledge import (
    DEFAULT_MAX_DOWNLOAD_BYTES,
    PACK_BUILD_NOT_REQUESTED,
    build_engineering_knowledge_pack_draft,
    default_engineering_knowledge_archive_base_path,
    get_engineering_knowledge_pack_detail,
    pack_build_request_from_fields,
    resolve_engineering_knowledge_pack_for_task,
    search_engineering_knowledge_packs,
    search_engineering_knowledge_retrieval_index,
)
from ...services.engineering_knowledge.pack_access import PackAccessError
from ...services.engineering_knowledge.pack_lookup import find_visible_version_id
from ...services.engineering_knowledge.runtime_target import upgrade_target_from_request
from ..context import ToolContext
from ._engineering_pack_actor import changing_pack_actor, reading_pack_actor
from ._engineering_tool_params import bool_param, bounded_int, dict_param, text_param


class BuildEngineeringKnowledgePackTool:
    name = "build_engineering_knowledge_pack"
    description = (
        "Create a reviewable Engineering Knowledge Pack draft for exact source/target versions from archived source "
        "evidence and quality gates. Successful builds are submitted for human review, not published."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        # Structured fields only; the user's message is never parsed for a pack build.
        request = pack_build_request_from_fields(
            params,
            source_policy=dict_param(params, "source_policy"),
            freshness_policy=dict_param(params, "freshness_policy"),
            publish_policy=dict_param(params, "publish_policy"),
            review_policy=dict_param(params, "review_policy"),
        )
        if not request.is_pack_build_request:
            return {"status": PACK_BUILD_NOT_REQUESTED, "blockers": request.blockers, "pack_id": None}
        try:
            actor = await changing_pack_actor(context)
        except PackAccessError as refusal:
            return refusal.as_payload()
        result = await build_engineering_knowledge_pack_draft(
            context.db,
            request=request,
            trigger="agent_tool",
            archive_base_path=default_engineering_knowledge_archive_base_path(),
            source_overrides=_normalize_source_overrides(params.get("source_overrides")),
            # Never the archive itself: it holds the evidence of other people's unpublished packs.
            allowed_roots=[Path(context.workspace_root).expanduser().resolve()] if context.workspace_root else [],
            allow_network=bool_param(params.get("allow_network"), default=True),
            created_by_user_id=context.user_id or None,
            actor=actor,
            max_download_bytes=bounded_int(
                params.get("max_download_bytes"),
                default=DEFAULT_MAX_DOWNLOAD_BYTES,
                minimum=1,
                maximum=DEFAULT_MAX_DOWNLOAD_BYTES,
            ),
        )
        await context.db.flush()
        return _build_summary(result)

    def is_read_only(self) -> bool:
        return False

    def is_concurrency_safe(self) -> bool:
        return False

    def is_enabled(self) -> bool:
        return True


class SearchEngineeringKnowledgePacksTool:
    name = "engineering_pack_search"
    description = (
        "Search published Engineering Knowledge Packs, and your own unpublished ones, by stack, version, topic, "
        "and evidence."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        return await search_engineering_knowledge_packs(
            context.db,
            actor=await reading_pack_actor(context),
            stack_key=text_param(params, "stack_key"),
            source_versions=dict_param(params, "source_versions"),
            target_versions=dict_param(params, "target_versions"),
            topic=text_param(params, "topic"),
            artifact=text_param(params, "artifact"),
            trust_tier=text_param(params, "trust_tier"),
            status=text_param(params, "status", "published"),
            quality_status=text_param(params, "quality_status", "passed"),
            limit=bounded_int(params.get("limit"), default=10, minimum=1, maximum=50),
        )

    def is_read_only(self) -> bool:
        return True


class RetrieveEngineeringKnowledgePackRecordsTool:
    name = "engineering_pack_retrieve"
    description = (
        "Search active published Engineering Pack retrieval records at pack, item, fact, and source level. "
        "Use this for citation-ready Java/Spring/vendor facts instead of loading a whole Pack."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        return await search_engineering_knowledge_retrieval_index(
            context.db,
            query=text_param(params, "query"),
            stack_key=text_param(params, "stack_key"),
            source_versions=dict_param(params, "source_versions"),
            target_versions=dict_param(params, "target_versions"),
            record_kind=text_param(params, "record_kind"),
            coverage_area=text_param(params, "coverage_area"),
            trust_tier=text_param(params, "trust_tier"),
            source_type=text_param(params, "source_type"),
            freshness_status=text_param(params, "freshness_status"),
            limit=bounded_int(params.get("limit"), default=10, minimum=1, maximum=50),
        )

    def is_read_only(self) -> bool:
        return True


class GetEngineeringKnowledgePackTool:
    name = "engineering_pack_get"
    description = "Load bounded Engineering Knowledge Pack details, sources, evidence metadata, and retrievable items."

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        actor = await reading_pack_actor(context)
        identifier = text_param(params, "pack_version_id") or text_param(params, "pack_key")
        return await get_engineering_knowledge_pack_detail(
            context.db,
            actor=actor,
            pack_version_id=await find_visible_version_id(context.db, actor, identifier),
            include_items=bool_param(params.get("include_items"), default=True),
            include_sources=bool_param(params.get("include_sources"), default=True),
            max_items=bounded_int(params.get("max_items"), default=12, minimum=1, maximum=50),
        )

    def is_read_only(self) -> bool:
        return True


class ResolveEngineeringKnowledgePackTool:
    name = "engineering_pack_resolve_for_task"
    description = "Resolve the published quality-passed Engineering Pack context for an exact migration target."

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return {"error": "Database session is required"}
        return await resolve_engineering_knowledge_pack_for_task(
            context.db,
            target=upgrade_target_from_request(params),
            max_items=bounded_int(params.get("max_items"), default=8, minimum=1, maximum=25),
        )

    def is_read_only(self) -> bool:
        return True


def _build_summary(result: Any) -> dict[str, Any]:
    run, pack, version = result.build_run, result.pack, result.pack_version
    return {
        "status": run.status,
        "build_run_id": run.id,
        "pack_id": pack.id if pack else None,
        "pack_key": pack.key if pack else None,
        "pack_version_id": version.id if version else None,
        "pack_version": version.version if version else None,
        "archive_root": version.archive_root if version else None,
        "quality_status": version.quality_status if version else "blocked",
        "publish_decision": run.publish_decision,
        "approval_status": run.approval_status,
        "blockers": result.blockers,
        "source_plan_count": len((run.source_plan or {}).get("sources") or []),
        "archived_source_count": result.quality_report.get("archived_source_count", 0),
        "quality_report": result.quality_report,
    }


def _normalize_source_overrides(value: Any) -> dict[str, Path]:
    if isinstance(value, dict):
        return {str(key): Path(str(path)) for key, path in value.items() if str(key).strip() and str(path).strip()}
    if not isinstance(value, list):
        return {}
    overrides: dict[str, Path] = {}
    for item in value:
        if not isinstance(item, dict):
            continue
        source_key = str(item.get("source_key") or item.get("key") or "").strip()
        path = str(item.get("path") or item.get("file_path") or "").strip()
        if source_key and path:
            overrides[source_key] = Path(path)
    return overrides
