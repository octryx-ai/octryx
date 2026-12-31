"""Payloads of the Confluence write operations, and their single send."""

from typing import Any

import httpx

from ..services.outbound_egress import require_write_answer


async def send_write(client: httpx.AsyncClient, method: str, url: str, **request: Any) -> httpx.Response:
    response = await client.request(method, url, follow_redirects=False, **request)
    require_write_answer(response)
    response.raise_for_status()
    return response


def build_create_page_payload(
    *,
    space_key: str,
    title: str,
    storage_content: str,
    parent_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "type": "page",
        "title": title,
        "space": {"key": space_key},
        "body": {"storage": {"value": storage_content, "representation": "storage"}},
    }
    if parent_id:
        payload["ancestors"] = [{"id": parent_id}]
    return payload


def build_update_page_payload(
    *,
    title: str,
    version_number: int,
    storage_content: str,
) -> dict[str, Any]:
    return {
        "type": "page",
        "title": title,
        "version": {"number": version_number},
        "body": {"storage": {"value": storage_content, "representation": "storage"}},
    }


def build_add_comment_payload(*, page_id: str, storage_content: str) -> dict[str, Any]:
    return {
        "type": "comment",
        "container": {"id": page_id, "type": "page"},
        "body": {
            "storage": {
                "value": storage_content,
                "representation": "storage",
            }
        },
    }
