"""Read tools over the governed Engineering Knowledge Graph."""

from __future__ import annotations

from typing import Any

from ...services.engineering_knowledge import (
    engineering_knowledge_policy_from_project_config,
    search_engineering_knowledge_graph,
)
from ..context import ToolContext
from ._engineering_tool_params import bool_param, bounded_int, list_param, text_param


class SearchEngineeringKnowledgeTool:
    name = "search_engineering_knowledge"
    description = (
        "Search governed Engineering Knowledge Graph facts. Returns compact source-backed guidance filtered by scope, "
        "classification, trust level, and validity. Prefer this for coding standards, fix patterns, vulnerabilities, "
        "pipeline patterns, reviewer expertise, and technology baselines."
    )

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        return await _execute_graph_search(context, params=params)

    def is_read_only(self) -> bool:
        return True

    def is_concurrency_safe(self) -> bool:
        return True


class GetRepositoryPatternsTool:
    name = "get_repository_patterns"
    description = "Retrieve governed fix, failure, policy, and technology patterns for a repository or project."

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        return await _execute_graph_search(
            context,
            params=params,
            default_node_types=["fix_pattern", "failure_pattern", "policy_finding", "technology", "runtime"],
        )

    def is_read_only(self) -> bool:
        return True

    def is_concurrency_safe(self) -> bool:
        return True


class GetVulnerabilityFixKnowledgeTool:
    name = "get_vulnerability_fix_knowledge"
    description = "Retrieve governed vulnerability and fix-pattern knowledge for a CVE, package, dependency, or stack."

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        return await _execute_graph_search(
            context,
            params=_with_joined_query(params, ("query", "cve", "package", "dependency", "technology")),
            default_node_types=["vulnerability", "fix_pattern", "policy_finding", "library"],
        )

    def is_read_only(self) -> bool:
        return True

    def is_concurrency_safe(self) -> bool:
        return True


class GetPipelineFailurePatternsTool:
    name = "get_pipeline_failure_patterns"
    description = "Retrieve governed build, CI/CD, and pipeline failure patterns with source evidence."

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        return await _execute_graph_search(
            context,
            params=params,
            default_node_types=["failure_pattern", "build_pipeline", "pipeline_stage", "fix_pattern"],
        )

    def is_read_only(self) -> bool:
        return True

    def is_concurrency_safe(self) -> bool:
        return True


class GetReviewerExpertiseTool:
    name = "get_reviewer_expertise"
    description = "Retrieve governed reviewer, team, and ownership expertise facts for routing code reviews."

    async def execute(self, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        return await _execute_graph_search(
            context,
            params=_with_joined_query(params, ("query", "reviewer", "team", "technology")),
            default_node_types=["reviewer", "team", "repository", "technology"],
        )

    def is_read_only(self) -> bool:
        return True

    def is_concurrency_safe(self) -> bool:
        return True


def _with_joined_query(params: dict[str, Any], names: tuple[str, ...]) -> dict[str, Any]:
    query = " ".join(filter(None, (text_param(params, name) for name in names)))
    return {**params, "query": query or params.get("query")}


async def _execute_graph_search(
    context: ToolContext,
    *,
    params: dict[str, Any],
    default_node_types: list[str] | None = None,
) -> dict[str, Any]:
    if context.db is None:
        return {"error": "Database session is required"}
    policy = engineering_knowledge_policy_from_project_config(context.project_config)
    node_types = list_param(params.get("node_types") or params.get("node_type"))
    include_silver = bool_param(params.get("include_silver"), default=False) and bool(policy["include_silver"])
    repository_id = str(
        params.get("repository_id")
        or params.get("code_repository_id")
        or (context.project_config or {}).get("repository_id")
        or ""
    ).strip()
    return await search_engineering_knowledge_graph(
        context.db,
        query=text_param(params, "query"),
        node_types=node_types or default_node_types,
        repository_id=repository_id or None,
        project_ids=[str(item) for item in (context.project_ids or []) if str(item).strip()],
        allowed_classifications=_classifications(params.get("classification"), policy["allowed_classifications"]),
        include_silver=include_silver,
        limit=bounded_int(params.get("limit"), default=10, minimum=1, maximum=25),
    )


def _classifications(value: Any, policy_classifications: list[str]) -> list[str]:
    requested = list_param(value)
    if not requested:
        return policy_classifications
    allowed = {item.strip().lower() for item in policy_classifications}
    return [item for item in requested if item.strip().lower() in allowed]


__all__ = [
    "GetPipelineFailurePatternsTool",
    "GetRepositoryPatternsTool",
    "GetReviewerExpertiseTool",
    "GetVulnerabilityFixKnowledgeTool",
    "SearchEngineeringKnowledgeTool",
]
