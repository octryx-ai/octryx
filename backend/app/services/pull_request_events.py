"""A pull request webhook read into one event, for the review bot and the flow triggers. Each installed provider
package reads its own payloads (its ``pull_request_events`` module, ``READER``); without one nothing is read."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from ..connector_registry import provider_modules


@dataclass(frozen=True, slots=True)
class PullRequestEvent:
    repository: str  # ``<provider>:<path>``
    pr_id: str
    head_sha: str
    source_branch: str
    target_branch: str
    title: str = ""
    author: str = ""
    url: str = ""
    draft: bool = False
    #: The source branch lives in another repository (a fork): the bot cannot check it out by branch name.
    fork: bool = False
    #: The author's account id where the provider's ``author`` is only a display name; empty where ``author`` is the
    #: login itself. Whose seat reviews (``seat_choice``).
    author_id: str = ""

    @property
    def provider(self) -> str:
        return self.repository.partition(":")[0]

    def as_context(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class WebhookReader:

    position: int  # who is asked first when a payload matches two providers
    claims: Callable[[Any, Mapping[str, str]], bool]
    read: Callable[[Any, Mapping[str, str]], Any]


def payload_value(data: Any, *path: str) -> Any:
    for key in path:
        data = data.get(key) if isinstance(data, Mapping) else None
    return data


def payload_text(data: Any, *path: str) -> str:
    value = payload_value(data, *path)
    return "" if value is None else str(value).strip()


def header_value(headers: Mapping[str, str], name: str) -> str:
    return next((str(value) for key, value in headers.items() if key.lower() == name), "")


def make_event(provider: str, path: str, pr_id: str, sha: str, source: str, target: str,
               **facts: Any) -> PullRequestEvent | None:
    if not path or "/" not in path or not pr_id or not source:
        return None
    return PullRequestEvent(f"{provider}:{path}", pr_id, sha, source, target, **facts)


def read_webhook(readers: Iterable[WebhookReader], payload: Any, headers: Mapping[str, str]) -> Any:
    for reader in sorted(readers, key=lambda item: item.position):
        if reader.claims(payload, headers):
            return reader.read(payload, headers)
    return None


def pull_request_event(payload: Any, headers: Mapping[str, str]) -> PullRequestEvent | None:
    readers = [module.READER for module in provider_modules("pull_request_events", point="review.events").values()]
    return read_webhook(readers, payload, headers)


__all__ = ["PullRequestEvent", "WebhookReader", "header_value", "make_event", "payload_text", "payload_value",
           "pull_request_event", "read_webhook"]
