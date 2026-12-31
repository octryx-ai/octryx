PRESET = {
    "label": "GitHub",
    "description": (
        'GitHub API access for repositories, pull requests, issues and GitHub Actions '
        'workflows, including managed repository creation.'
    ),
    "fields": [
        "github_url",
        "github_token",
        "github_owner",
        "github_owner_type",
        "github_allowed_repositories",
    ],
    "secret_fields": ["github_token"],
    "tools": [
        {"name": "list_github_repositories", "description": "List configured GitHub repositories"},
        {
            "name": "create_github_repository",
            "description": "Create a new GitHub repository via the configured connector",
        },
        {"name": "list_github_pull_requests", "description": "List pull requests of an allowed repository"},
        {"name": "list_github_action_runs", "description": "List GitHub Actions workflow runs"},
        {"name": "get_job_logs", "description": "Get GitHub Actions job logs"},
        {"name": "get_pipeline_logs", "description": "Aggregate GitHub Actions workflow run logs"},
        {"name": "trigger_workflow", "description": "Trigger a GitHub Actions workflow"},
        {"name": "retry_job", "description": "Retry a GitHub Actions job"},
        {"name": "cancel_pipeline", "description": "Cancel a GitHub Actions workflow run"},
        {"name": "list_artifacts", "description": "List GitHub Actions artifacts"},
        {"name": "get_artifact", "description": "Get GitHub Actions artifact metadata"},
        {"name": "get_test_results", "description": "Summarize GitHub Actions test results"},
    ],
    "example": {
        "github_url": "https://api.github.com",
        "github_token": "github-personal-access-token",
        "github_owner": "example-org",
        "github_owner_type": "org",
        "github_allowed_repositories": ["octryx", "sample-platform"],
    },
}
