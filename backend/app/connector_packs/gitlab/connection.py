"""GitLab: named connections per instance or technical user, bound to groups or projects."""

from __future__ import annotations

from app.services.named_connections.descriptor import (
    CASE_LOWER,
    UNSCOPED_SINGLE,
    Allowlist,
    Binding,
    ConnectorDescriptor,
    Field,
    require_fields,
)
from app.services.named_connections.repository_unit import (
    SEGMENT,
    SHARED_CI_TOOLS,
    repositories_only,
    text,
    token_guard,
)


def _project_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    project = text(params.get("project") or params.get("project_id"))
    return (project.strip("/"),) if project and not project.isdigit() else ()


def _complete(config: dict) -> None:
    require_fields(config, "gitlab_url", "gitlab_token")


DESCRIPTOR = ConnectorDescriptor(
    connector="gitlab",
    binding=Binding("group or project", "Groups or projects", rf"{SEGMENT}(/{SEGMENT})*", CASE_LOWER,
                    "group, group/project", hierarchical=True),
    fields=(
        Field("gitlab_url", "GitLab URL", kind="url", required=True, placeholder="https://gitlab.example.com"),
        Field("gitlab_group", "Default group"),
        Field("gitlab_token", "Token", kind="secret", required=True),
    ),
    usable_field="gitlab_url",
    request_keys=_project_keys,
    allowlist=Allowlist("gitlab_allowed_projects", narrow=repositories_only),
    unscoped=UNSCOPED_SINGLE,
    tool_names=frozenset({
        "read_gitlab_file", "list_gitlab_branches", "create_gitlab_branch", "prepare_gitlab_repository",
        "commit_and_push_gitlab_repository_branch", "get_gitlab_merge_request", "create_gitlab_merge_request",
        "update_gitlab_merge_request", "list_gitlab_merge_request_heads", "post_gitlab_merge_request_review",
        "get_gitlab_commit_checks",
    }),
    shared_tools=SHARED_CI_TOOLS,
    complete=_complete,
    runtime_guard=token_guard("gitlab_url", "gitlab_token"),
    testable=False,
)

__all__ = ["DESCRIPTOR"]
