"""Whether an answer confirms a write: a redirect or a login page in its place proves neither delivery nor refusal."""

from __future__ import annotations

import httpx

_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "LIST"})


class UnconfirmedWriteError(httpx.HTTPStatusError):
    def __init__(self, response: httpx.Response) -> None:
        # Never the location: it can carry a ticket.
        super().__init__(f"write_unconfirmed: HTTP {response.status_code} does not confirm the write, which may have "
                         "been carried out. Check the target before sending it again.",
                         request=response.request, response=response)


def is_read_method(method: str) -> bool:
    return method.upper() in _READ_METHODS


def confirms_write(response: httpx.Response) -> bool:
    if 300 <= response.status_code < 400:
        return False
    page = "text/html" in response.headers.get("content-type", "").lower()
    return not (response.is_success and page and response.content)


def require_write_answer(response: httpx.Response) -> None:
    if not confirms_write(response):
        raise UnconfirmedWriteError(response)


__all__ = ["UnconfirmedWriteError", "confirms_write", "is_read_method", "require_write_answer"]
