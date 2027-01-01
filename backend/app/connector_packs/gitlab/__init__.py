"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
        Extension("connections.accounts", "accounts"),
        Extension("review.bot", "review_bot"),
        Extension("review.events", "pull_request_events"),
        Extension("workflow.scm", "workflow_scm"),
        Extension("workflow.watch", "workflow_watch"),
    ),
    scope_key="repositories",
    repository=True,
    repository_host="app.connector_packs.gitlab.repository:HOST",
    definitions=(24, "app.tool_definitions.gitlab:get_gitlab_definitions"),
    key="gitlab",
    label="GitLab",
    order=11,
    preset="app.connector_packs.gitlab.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.scm:GITLAB",
    descriptor_order=7,
    tools=(
        (1107, "list_gitlab_projects", "app.tools.connectors.gitlab:ListGitLabProjectsTool"),
        (1108, "read_gitlab_file", "app.tools.connectors.gitlab_source_control:ReadGitLabFileTool"),
        (1109, "list_gitlab_branches", "app.tools.connectors.gitlab_source_control:ListGitLabBranchesTool"),
        (1110, "create_gitlab_branch", "app.tools.connectors.gitlab_source_control:CreateGitLabBranchTool"),
        (
            1111,
            "prepare_gitlab_repository",
            "app.tools.connectors.gitlab_repository_prepare:PrepareGitLabRepositoryTool",
        ),
        (
            1112,
            "commit_and_push_gitlab_repository_branch",
            "app.tools.connectors.gitlab_repository_push:CommitAndPushGitLabRepositoryBranchTool",
        ),
        (1113, "list_gitlab_merge_requests", "app.tools.connectors.gitlab:ListGitLabMergeRequestsTool"),
        (1114, "get_gitlab_merge_request", "app.tools.connectors.gitlab_merge_requests:GetGitLabMergeRequestTool"),
        (
            1115,
            "create_gitlab_merge_request",
            "app.tools.connectors.gitlab_merge_requests:CreateGitLabMergeRequestTool",
        ),
        (
            1116,
            "update_gitlab_merge_request",
            "app.tools.connectors.gitlab_merge_requests:UpdateGitLabMergeRequestTool",
        ),
        (1117, "list_gitlab_pipelines", "app.tools.connectors.gitlab:ListGitLabPipelinesTool"),
        (
            1118,
            "list_gitlab_merge_request_heads",
            "app.tools.connectors.gitlab_mr_review:ListGitLabMergeRequestHeadsTool",
        ),
        (1119, "get_gitlab_commit_checks", "app.tools.connectors.gitlab_commit_checks:GetGitLabCommitChecksTool"),
        (
            1120,
            "post_gitlab_merge_request_review",
            "app.tools.connectors.gitlab_mr_review:PostGitLabMergeRequestReviewTool",
        ),
    ),
)
