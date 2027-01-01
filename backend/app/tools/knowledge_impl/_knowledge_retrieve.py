"""Compatibility views over the same Workspace evidence as knowledge_search."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ...services.knowledge_retrieval import MODE_LOCAL, MODE_MIX, MODE_NAIVE, build_context_block
from ...services.knowledge_retrieval.global_answer import synthesize_global_answer
from ...services.prompt_catalog.out_of_turn import render_prompt_for_scope, single_workspace
from ...tool_definitions.knowledge_evidence import MAX_TOOL_RESULT_LIMIT
from ..context import ToolContext
from ..knowledge_evidence import failure, knowledge_scope
from ..knowledge_evidence.search import KnowledgeSearchTool
from ._knowledge_workspace_scope import knowledge_workspace_scope

MODE_GLOBAL = "global"
_MODES = {MODE_NAIVE, MODE_LOCAL, MODE_MIX, MODE_GLOBAL}
DISPATCH_OWNER = "knowledge_graph_runtime"


def _graph_views(facts):
    entities = {}
    relations = []
    statements = []
    for fact in facts:
        source, target = fact["source_entity"], fact["target_entity"]
        proof = {key: fact[key] for key in ("workspace", "evidence_key", "revision_id", "cite_as", "source_url")}
        for endpoint in (source, target):
            if endpoint:
                entities.setdefault((fact["workspace"], endpoint), {
                    "display_name": endpoint, "node_type": "entity", **proof,
                })
        if source and target:
            relations.append({"from": source, "to": target, "edge_type": fact["kind"], **proof})
        statements.append({"subject": source or fact["kind"], "statement": fact["fact"], **proof})
    return list(entities.values()), relations, statements


def _views(answer, mode, query):
    graph = answer.get("facts", {})
    evidence = answer.get("evidence", [])
    entities, relations, facts = _graph_views(graph.get("facts", []))
    chunks = [
        {**item, "id": item["evidence_key"], "source_ref": item["cite_as"]}
        for item in evidence if mode in (MODE_MIX, MODE_NAIVE)
    ]
    # Old community rollups have no span-level ACLs. Build summaries only from this read's cited passages.
    return {
        **answer, "mode": mode, "query": query, "project_id": answer.get("workspace_id"),
        "keywords": {}, "chunks": chunks, "entities": entities, "relations": relations, "facts": facts,
        "graph_state": graph.get("state", "not_requested"), "communities": [], "global_answer": None,
        "result_kind": "current_evidence", "community_state": "uncited_reports_excluded",
    }


class KnowledgeRetrieveTool:
    name = "knowledge_retrieve"
    description = "Retrieve cited passages, relationships or a synthesis from authorized Workspace evidence."

    async def execute(self, params: dict, context: ToolContext) -> dict[str, Any]:
        if context.db is None:
            return failure("unavailable")
        if not isinstance(params, dict):
            return failure("invalid_request")
        anchor = knowledge_workspace_scope(context, project_id=params.get("project_id"))
        if not anchor.allowed:
            return anchor.denial_result(owner=DISPATCH_OWNER)
        selected = replace(context, project_config={**context.project_config, "project_id": anchor.selected_project_id})
        scope = await knowledge_scope(params, selected)
        if isinstance(scope, dict):
            return scope
        query = params.get("query")
        if not isinstance(query, str) or not query.strip():
            return failure("invalid_request")
        mode = str(params.get("mode") or MODE_MIX).strip().lower()
        limit = params.get("limit", 8)
        if mode not in _MODES or type(limit) is not int or not 1 <= limit <= 25:
            return failure("invalid_request")
        # Limits above the search maximum stay accepted for existing callers; the answer states what was applied.
        applied = min(limit, MAX_TOOL_RESULT_LIMIT)
        answer = await KnowledgeSearchTool().search_in_scope(
            {**params, "limit": applied}, selected, scope,
            expand=mode in (MODE_LOCAL, MODE_MIX),
        )
        result = _views(answer, mode, query.strip())
        result["result_limit"] = {"requested": limit, "applied": applied, "maximum": MAX_TOOL_RESULT_LIMIT,
                                  "capped": limit > applied}
        if mode == MODE_GLOBAL:
            projects = [*anchor.anchor_ids, *(source.authorized.project_id for source in scope.sources)]
            project_ids = list(dict.fromkeys(projects))
            result.update(await synthesize_global_answer(
                context.db, query.strip(), project_ids=project_ids, workspace_id=single_workspace(project_ids),
                evidence=result.get("evidence") or [], render_prompt=render_prompt_for_scope))
        result["context"] = result["global_answer"] or build_context_block(result)
        result["counts"] = {key: len(result[key]) for key in ("chunks", "entities", "relations", "facts", "communities")}
        return result
