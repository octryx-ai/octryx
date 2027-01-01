"""Host and connector failures as the refresh's own error codes."""

from __future__ import annotations

import httpx

from ..secure_work.pull_requests.host_read import PullRequestHostError


def error_from_status(status: int, host: str) -> PullRequestHostError:
    if status == 404:
        return PullRequestHostError("host_not_found", f"{host} does not know this pull request (HTTP 404).",
                                    status_code=status)
    if status in (401, 403):
        return PullRequestHostError("host_permission", f"{host} refused the connection's account (HTTP {status}).",
                                    status_code=status)
    if status in (408, 425, 429) or status >= 500:
        return PullRequestHostError("host_unavailable", f"{host} is unavailable (HTTP {status}).", status_code=status)
    return PullRequestHostError("host_rejected", f"{host} rejected the request (HTTP {status}).", status_code=status)


def host_error(error: BaseException, host: str) -> PullRequestHostError:
    # Never the URL, a header or a credential.
    if isinstance(error, PullRequestHostError):
        return error
    if isinstance(error, httpx.HTTPStatusError):
        return error_from_status(error.response.status_code, host)
    if isinstance(error, httpx.TransportError | TimeoutError | ConnectionError):
        return PullRequestHostError("host_unavailable", f"{host} could not be reached ({type(error).__name__}).")
    if isinstance(error, ValueError):  # a call the connection's deployment does not serve
        return PullRequestHostError("connection_not_configured", str(error))
    return PullRequestHostError("host_rejected", f"{host} call failed ({type(error).__name__}).")


__all__ = ["error_from_status", "host_error"]
