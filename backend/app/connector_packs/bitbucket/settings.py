from app.connector_packs.settings import KNOWLEDGE_IMPORT_FIELDS

PRESET = {
    "label": "Bitbucket",
    "description": (
        "Bitbucket Server/Data Center (username and password, HTTP access token, or OpenID Connect client "
        "credentials) or Bitbucket Cloud (bitbucket.org, Atlassian account email and API token): "
        "authentication, base URL and explicit repo allowlist."
    ),
    "fields": [
        "bitbucket_deployment",
        "bitbucket_url",
        "bitbucket_auth_mode",
        "bitbucket_username",
        "bitbucket_password",
        "bitbucket_token",
        "bitbucket_oidc_token_url",
        "bitbucket_oidc_client_id",
        "bitbucket_oidc_client_secret",
        "bitbucket_oidc_scope",
        "bitbucket_oidc_audience",
        "bitbucket_oidc_client_auth",
        "bitbucket_allowed_repos",
        *KNOWLEDGE_IMPORT_FIELDS,
    ],
    "secret_fields": ["bitbucket_password", "bitbucket_token", "bitbucket_oidc_client_secret"],
    "tools": [
        {"name": "list_bitbucket_repositories", "description": "List accessible repositories"},
        {"name": "read_bitbucket_file", "description": "Read a file from a repository"},
        {"name": "list_bitbucket_directory", "description": "List files in a directory"},
        {"name": "list_bitbucket_commits", "description": "List commits for a branch"},
        {"name": "list_recent_bitbucket_commits", "description": "List commits from the last N days"},
        {"name": "get_bitbucket_commit_changes", "description": "Get changed files in a commit"},
        {"name": "prepare_bitbucket_repository", "description": "Clone/pull a repo locally"},
        {"name": "commit_and_push_repository_branch", "description": "Commit and push changes"},
        {"name": "list_bitbucket_branches", "description": "List branches of a repository"},
        {"name": "create_bitbucket_branch", "description": "Create a new branch"},
        {"name": "list_bitbucket_pull_requests", "description": "List pull requests"},
        {"name": "get_bitbucket_pull_request", "description": "Get PR details with diff and comments"},
        {"name": "create_bitbucket_pull_request", "description": "Open a new pull request"},
        {"name": "add_bitbucket_pull_request_comment", "description": "Comment on a pull request"},
        {"name": "list_bitbucket_pull_request_heads", "description": "Open pull requests with their head commits"},
        {"name": "post_bitbucket_pull_request_review", "description": "Post the Octryx review on a pull request"},
        {"name": "get_bitbucket_build_statuses", "description": "Build statuses of a commit or branch head"},
        {"name": "get_bitbucket_diff", "description": "Get diff content of a commit or ref range"},
    ],
    "example": {
        "bitbucket_url": "https://bitbucket.example.com/bitbucket",
        "bitbucket_username": "user",
        "bitbucket_password": "app-password",
        "bitbucket_allowed_repos": [
            {"project_key": "PROJ1", "repo_slug": "repo-1", "enabled": True},
            {"project_key": "PROJ2", "repo_slug": "repo-2", "enabled": False},
        ],
        "knowledge_import_enabled": True,
        "knowledge_import_profile": "bitbucket_repository",
        "knowledge_import_frequency": "hourly",
        "knowledge_import_scope": {},
        "knowledge_import_limits": {
            "repo_limit": 20,
            "commit_limit": 20,
            "request_timeout_seconds": 20,
            "source_limit": 6,
        },
        "knowledge_import_retention": {"replace_snapshot": True},
    },
}
