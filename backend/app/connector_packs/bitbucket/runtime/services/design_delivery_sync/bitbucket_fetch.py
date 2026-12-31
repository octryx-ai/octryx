"""Bitbucket fetch helpers for design delivery sync."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.connector_auth.atlassian import credential_auth, resolve_credential
from app.services.connector_auth.atlassian_modes import BITBUCKET
from app.services.design_delivery_sync.scm_common import resolved_provider_config
from app.services.design_delivery_sync.sources import DeliverySource
from app.services.outbound_egress import CONNECTION_BITBUCKET, egress_transport


def bitbucket_repo_from_remote(remote_url: str) -> tuple[str, str] | None:
    raw = str(remote_url or "").strip()
    if not raw:
        return None
    cleaned = raw
    if "@" in cleaned and ":" in cleaned and "://" not in cleaned:
        cleaned = cleaned.split(":", 1)[1]
    split = urlsplit(cleaned if "://" in cleaned else f"https://placeholder/{cleaned.lstrip('/')}")
    parts = [part for part in split.path.strip("/").split("/") if part]
    if len(parts) >= 3 and parts[-3].lower() == "scm":
        project_key = parts[-2]
        repo_slug = parts[-1]
    elif len(parts) >= 4 and parts[-4].lower() == "projects" and parts[-2].lower() == "repos":
        project_key = parts[-3]
        repo_slug = parts[-1]
    elif len(parts) >= 2:
        project_key = parts[-2]
        repo_slug = parts[-1]
    else:
        return None
    if repo_slug.endswith(".git"):
        repo_slug = repo_slug[:-4]
    return (project_key, repo_slug) if project_key and repo_slug else None


async def resolved_bitbucket_config(db: AsyncSession) -> dict[str, Any]:
    return await resolved_provider_config(db, "bitbucket")


def _auth(config: dict[str, Any]) -> httpx.Auth | None:
    credential = resolve_credential(BITBUCKET, config)
    return credential_auth(credential) if credential is not None else None


async def fetch_bitbucket_releases(
    db: AsyncSession,
    *,
    project_key: str,
    repo_slug: str,
    limit: int,
) -> list[dict[str, Any]]:
    config = await resolved_bitbucket_config(db)
    base_url = str(config.get("bitbucket_url") or "").strip().rstrip("/")
    auth = _auth(config)
    if not base_url or auth is None:
        return []
    async with httpx.AsyncClient(
        timeout=30, auth=auth, follow_redirects=True, transport=egress_transport(CONNECTION_BITBUCKET)
    ) as client:
        response = await client.request(
            "GET",
            f"{base_url}/rest/api/1.0/projects/{project_key}/repos/{repo_slug}/tags",
            params={"limit": max(1, min(limit, 200))},
        )
        response.raise_for_status()
        payload = response.json()
    return [
        {
            "external_id": f"bitbucket-tag#{str(item.get('displayId') or item.get('id') or '')}",
            "title": str(item.get("displayId") or item.get("id") or ""),
            "body": str((item.get("latestCommit") or "") or ""),
            "url": "",
            "state": "completed",
            "tag_name": str(item.get("displayId") or item.get("id") or ""),
            "provider": "bitbucket",
            "repository_name": f"{project_key}/{repo_slug}",
            "object_kind": "tag",
            "number": None,
        }
        for item in (payload.get("values") or [])
        if str(item.get("displayId") or item.get("id") or "").strip()
    ]


async def fetch_bitbucket_checkpoints(
    db: AsyncSession,
    *,
    project_key: str,
    repo_slug: str,
    limit: int,
) -> list[dict[str, Any]]:
    config = await resolved_bitbucket_config(db)
    base_url = str(config.get("bitbucket_url") or "").strip().rstrip("/")
    auth = _auth(config)
    if not base_url or auth is None:
        return []
    async with httpx.AsyncClient(
        timeout=30, auth=auth, follow_redirects=True, transport=egress_transport(CONNECTION_BITBUCKET)
    ) as client:
        response = await client.request(
            "GET",
            f"{base_url}/rest/api/1.0/projects/{project_key}/repos/{repo_slug}/commits",
            params={"limit": max(1, min(limit, 100))},
        )
        response.raise_for_status()
        payload = response.json()
    return [
        {
            "external_id": f"bitbucket-commit#{str(item.get('id') or '')[:12]}",
            "title": str(item.get("message") or "Pipeline checkpoint").splitlines()[0][:240],
            "body": str(item.get("message") or ""),
            "url": "",
            "state": "completed",
            "provider": "bitbucket",
            "repository_name": f"{project_key}/{repo_slug}",
            "object_kind": "commit_checkpoint",
            "number": None,
            "branch": "",
            "head_sha": str(item.get("id") or ""),
            "event": "commit",
            "conclusion": "success",
        }
        for item in (payload.get("values") or [])
    ]


def _repository(remote_url: str) -> dict[str, str] | None:
    parsed = bitbucket_repo_from_remote(remote_url)
    return {"project_key": parsed[0], "repo_slug": parsed[1]} if parsed else None


SOURCE = DeliverySource(
    label="Bitbucket",
    position=1,
    repository=_repository,
    fetchers={"release": fetch_bitbucket_releases, "checkpoint": fetch_bitbucket_checkpoints},
    default=True,
)
