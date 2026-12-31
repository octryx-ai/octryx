"""Literal-parameter grammar of the request analysis."""

from __future__ import annotations

import re

from app import provider_policy

LIMIT_PATTERN = re.compile(
    r"\b(?:limit|max(?:imum)?|top|first|only)\s+(?P<value>\d+)\b|\b(?P<count>\d+)\s+(?:page|pages|ticket|tickets|issue|issues|result|results|repo|repos|repositories|repository|commit|commits)\b",
    re.IGNORECASE,
)
IMPLICIT_LIMIT_PARAM_KEYS: dict[str, tuple[str, ...]] = {
    **provider_policy.mapping("LIMIT_PARAMS"),
    "list_recent_bitbucket_commits": ("limit", "per_repo_limit"),
    "list_bitbucket_commits": ("limit",),
    "list_bitbucket_branches": ("limit",),
    "list_bitbucket_pull_requests": ("limit",),
    "list_workspace_directory": ("limit",),
    "list_workspace_git_commits": ("limit",),
    "load_tool_artifact": ("max_items",),
}
GENERIC_READ_LIMIT_KEYS: tuple[str, ...] = (
    "limit",
    "per_page",
    "page_size",
    "count",
    "max_results",
    "max_jobs",
)
