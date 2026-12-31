"""The same-origin check of the web forms: a request a foreign page sent is refused by its Origin or Referer."""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status

from ..http_security import current_request_origin

__all__ = ["validate_browser_origin_headers"]


def _header_origin(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


def validate_browser_origin_headers(request: Request, *, require_headers: bool = False) -> None:
    origin = _header_origin(request.headers.get("origin")) or _header_origin(request.headers.get("referer"))
    if origin:
        if origin != current_request_origin(request):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request blocked")
        return
    if require_headers:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing same-origin browser headers")
