"""GitLab as a repository host: its addresses."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.secure_work.pull_requests.record_identity import web_host

PUBLIC_WEB_URL = "https://gitlab.com"


class GitLabRepositories:
    label = "GitLab"
    position = 1
    list_files = None
    pull_requests = None

    def web_host(self, config: Mapping[str, Any]) -> str:
        return web_host(config.get("gitlab_url"))

    def clone_url(self, config: Mapping[str, Any], repository: str) -> str:
        return f"{str(config.get('gitlab_url') or PUBLIC_WEB_URL).rstrip('/')}/{repository}.git"


HOST = GitLabRepositories()

__all__ = ["HOST", "GitLabRepositories"]
