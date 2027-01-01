"""The repository hosts of the installed providers, each named by its manifest's ``repository_host``."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Protocol

from octryx_connectors.provider import resolve

from app.connector_registry import providers


class PullRequestSource(Protocol):
    def deployment(self, config: Mapping[str, Any]) -> str: ...

    def label(self, deployment: str) -> str: ...

    def client(self, deployment: str) -> Any: ...

    async def access_refusal(self, context: Any, *, owner: str, repository: str) -> Any | None: ...

    def host_error(self, error: BaseException, host: str) -> Exception: ...


class RepositoryHost(Protocol):
    label: str
    position: int  # its place in the list of connections a person chooses from
    #: ``None``: the provider's files are first read by a run.
    list_files: Callable[[dict[str, Any], str, str], Awaitable[list[str] | None]] | None
    #: ``None``: recorded pull requests of this provider are not refreshed from their host.
    pull_requests: PullRequestSource | None

    def web_host(self, config: Mapping[str, Any]) -> str: ...

    def clone_url(self, config: Mapping[str, Any], repository: str) -> str: ...


def repository_host(provider: object) -> RepositoryHost | None:
    spec = providers().get(str(provider or "").strip().lower())
    return resolve(spec.repository_host) if spec is not None and spec.repository_host else None


def repository_connectors() -> tuple[str, ...]:
    return tuple(key for key, spec in providers().items() if spec.repository_host)


def pull_request_source(provider: object) -> PullRequestSource | None:
    host = repository_host(provider)
    return host.pull_requests if host is not None else None


def pull_request_providers() -> tuple[str, ...]:
    return tuple(key for key in repository_connectors() if pull_request_source(key) is not None)


__all__ = ["PullRequestSource", "RepositoryHost", "pull_request_providers", "pull_request_source",
           "repository_connectors", "repository_host"]
