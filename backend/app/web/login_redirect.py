"""The redirect of an anonymous page request to the sign-in page, keeping the page the user asked for."""

from __future__ import annotations

from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from ..services.auth.return_target import DEFAULT_RETURN_PATH, safe_return_path
from .cookie_principal import LOGIN_REDIRECT_PATH


def login_redirect(request: Request) -> RedirectResponse:
    query = request.url.query
    target = safe_return_path(request.url.path + (f"?{query}" if query else ""))
    # A form post cannot be repeated by returning to its URL, and the default target needs no parameter.
    if request.method not in {"GET", "HEAD"} or target in {None, DEFAULT_RETURN_PATH}:
        return RedirectResponse(url=LOGIN_REDIRECT_PATH, status_code=303)
    return RedirectResponse(url=f"{LOGIN_REDIRECT_PATH}?{urlencode({'next': target})}", status_code=303)


__all__ = ["login_redirect"]
