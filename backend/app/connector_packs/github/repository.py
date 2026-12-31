"""GitHub as a repository host: its addresses and the files a connection can list."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from app.services.github_url import PUBLIC_GITHUB_WEB_URL, github_web_base_url, normalize_github_api_base_url
from app.services.outbound_egress import CONNECTION_GITHUB, egress_transport
from app.services.secure_work.pull_requests.record_identity import web_host

from .pull_requests import SOURCE


async def github_tree(config: dict[str, Any], repository: str, branch: str) -> list[str] | None:
    api = normalize_github_api_base_url(config.get("github_url"))
    headers = {"Accept": "application/vnd.github+json"}
    if config.get("github_token"):
        headers["Authorization"] = f"Bearer {config['github_token']}"
    async with httpx.AsyncClient(timeout=20, transport=egress_transport(CONNECTION_GITHUB)) as client:
        response = await client.get(f"{api}/repos/{repository}/git/trees/{quote(branch, safe='')}",
                                    params={"recursive": "1"}, headers=headers)
    if response.status_code == 404:
        return None
    if response.status_code >= 400:
        raise HTTPException(409, {
            "code": "repository_unreadable",
            "message": f"The connection could not read {repository} (HTTP {response.status_code})."})
    return [str(entry.get("path") or "") for entry in response.json().get("tree") or [] if entry.get("type") == "blob"]


class GitHubRepositories:
    label = "GitHub"
    position = 0
    pull_requests = SOURCE

    def web_host(self, config: Mapping[str, Any]) -> str:
        return web_host(github_web_base_url(config.get("github_url")))

    def clone_url(self, config: Mapping[str, Any], repository: str) -> str:
        return f"{github_web_base_url(config.get('github_url')) or PUBLIC_GITHUB_WEB_URL}/{repository}.git"

    async def list_files(self, config: dict[str, Any], repository: str, branch: str) -> list[str] | None:
        return await github_tree(config, repository, branch)


HOST = GitHubRepositories()

__all__ = ["HOST", "GitHubRepositories", "github_tree"]
