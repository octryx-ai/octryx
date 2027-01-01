"""GitLab fetch helpers for design delivery sync."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.design_delivery_sync.scm_common import resolved_provider_config
from app.services.design_delivery_sync.sources import DeliverySource
from app.services.outbound_egress import CONNECTION_GITLAB, egress_transport


def gitlab_project_from_remote(remote_url: str) -> str | None:
    raw = str(remote_url or "").strip()
    if not raw:
        return None
    cleaned = raw
    if "@" in cleaned and ":" in cleaned and "://" not in cleaned:
        cleaned = cleaned.split(":", 1)[1]
    split = urlsplit(cleaned if "://" in cleaned else f"https://placeholder/{cleaned.lstrip('/')}")
    parts = [part for part in split.path.strip("/").split("/") if part]
    if len(parts) < 2:
        return None
    parts[-1] = parts[-1][:-4] if parts[-1].endswith(".git") else parts[-1]
    return "/".join(parts)


async def resolved_gitlab_config(db: AsyncSession) -> dict[str, Any]:
    return await resolved_provider_config(db, "gitlab")


def normalize_gitlab_base_url(config: dict[str, Any]) -> str:
    raw = str(config.get("gitlab_url") or "").strip().rstrip("/")
    if not raw:
        return ""
    return raw if raw.endswith("/api/v4") else raw + "/api/v4"


def gitlab_headers(config: dict[str, Any]) -> dict[str, str]:
    token = str(config.get("gitlab_token") or "").strip()
    return {"PRIVATE-TOKEN": token} if token else {}


async def fetch_gitlab_releases(db: AsyncSession, *, project_path: str, limit: int) -> list[dict[str, Any]]:
    config = await resolved_gitlab_config(db)
    base_url = normalize_gitlab_base_url(config)
    if not base_url:
        return []
    async with httpx.AsyncClient(
        timeout=30, follow_redirects=True, transport=egress_transport(CONNECTION_GITLAB)
    ) as client:
        response = await client.request(
            "GET",
            f"{base_url}/projects/{project_path}/releases",
            headers=gitlab_headers(config),
            params={"per_page": max(1, min(limit, 100))},
        )
        response.raise_for_status()
        payload = response.json()
    return [
        {
            "external_id": f"gitlab-release#{item.get('tag_name')}",
            "title": str(item.get("name") or item.get("tag_name") or ""),
            "body": str(item.get("description") or ""),
            "url": str(item.get("_links", {}).get("self") or ""),
            "state": "completed",
            "tag_name": item.get("tag_name"),
            "provider": "gitlab",
            "repository_name": project_path,
            "object_kind": "release",
            "number": item.get("tag_name"),
        }
        for item in (payload or [])[:limit]
    ]


async def fetch_gitlab_checkpoints(db: AsyncSession, *, project_path: str, limit: int) -> list[dict[str, Any]]:
    config = await resolved_gitlab_config(db)
    base_url = normalize_gitlab_base_url(config)
    if not base_url:
        return []
    async with httpx.AsyncClient(
        timeout=30, follow_redirects=True, transport=egress_transport(CONNECTION_GITLAB)
    ) as client:
        response = await client.request(
            "GET",
            f"{base_url}/projects/{project_path}/pipelines",
            headers=gitlab_headers(config),
            params={"per_page": max(1, min(limit, 100))},
        )
        response.raise_for_status()
        payload = response.json()
    return [
        {
            "external_id": f"gitlab-pipeline#{item.get('id')}",
            "title": f"Pipeline {item.get('id')}",
            "body": str(item.get("name") or ""),
            "url": str(item.get("web_url") or ""),
            "state": (
                "completed" if str(item.get("status") or "").lower() in {"success", "failed", "canceled"} else "active"
            ),
            "provider": "gitlab",
            "repository_name": project_path,
            "object_kind": "pipeline",
            "number": item.get("id"),
            "branch": item.get("ref"),
            "head_sha": item.get("sha"),
            "event": "",
            "conclusion": item.get("status"),
        }
        for item in (payload or [])[:limit]
    ]


def _repository(remote_url: str) -> dict[str, str] | None:
    project_path = gitlab_project_from_remote(remote_url)
    return {"project_path": quote(project_path, safe="")} if project_path else None


SOURCE = DeliverySource(
    label="GitLab",
    position=2,
    repository=_repository,
    fetchers={"release": fetch_gitlab_releases, "checkpoint": fetch_gitlab_checkpoints},
)
