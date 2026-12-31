"""The GitLab tools behind a run's source-control steps."""

REPOSITORY_FORM = "gitlab:<group>/<project>"
TOOLS = {"branch": "create_gitlab_branch", "prepare": "prepare_gitlab_repository",
         "push": "commit_and_push_gitlab_repository_branch", "pr": "create_gitlab_merge_request",
         "get_pr": "get_gitlab_merge_request"}

__all__ = ["REPOSITORY_FORM", "TOOLS"]
