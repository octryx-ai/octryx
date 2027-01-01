"""Bitbucket Server and Cloud as a repository host: their addresses."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.connector_auth.atlassian_modes import is_bitbucket_cloud
from app.services.secure_work.pull_requests.record_identity import web_host

from .pull_requests import SOURCE

CLOUD_HOST = "bitbucket.org"


class BitbucketRepositories:
    label = "Bitbucket"
    position = 2
    list_files = None
    pull_requests = SOURCE

    def web_host(self, config: Mapping[str, Any]) -> str:
        return CLOUD_HOST if is_bitbucket_cloud(config) else web_host(config.get("bitbucket_url"))

    def clone_url(self, config: Mapping[str, Any], repository: str) -> str:
        if is_bitbucket_cloud(config):
            return f"https://{CLOUD_HOST}/{repository}.git"
        project, slug = repository.split("/", 1)
        return f"{str(config.get('bitbucket_url') or '').rstrip('/')}/scm/{project.lower()}/{slug}.git"


HOST = BitbucketRepositories()

__all__ = ["HOST", "BitbucketRepositories"]
