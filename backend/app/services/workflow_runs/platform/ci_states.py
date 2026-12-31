"""Build results shared by status polling and inbound events, and the CI contract of a provider package."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ...provider_contributions import contributions
from .availability import BUILD_SERVER, capability_installed

CI_SUCCEEDED, CI_FAILED, CI_RUNNING, CI_UNKNOWN = "succeeded", "failed", "running", "unknown"


@dataclass(frozen=True, slots=True)
class CiProvider:
    key: str
    label: str
    states: Mapping[str, str]  # the provider's status word -> one of the results above
    # A repository provider: ``(db, run, ref, workflow, dispatch) -> CiResult`` for the run's branch.
    read_branch: Callable[..., Awaitable[Any]] | None = None
    # A build server: ``(db, run) -> client | None`` on the Workspace's connection, with ``trigger_build(job)``.
    connect: Callable[..., Awaitable[Any]] | None = None
    # ``(client, job, head) -> CiResult`` and, for a queued deploy, ``(client, job, queue_url, build_number)``.
    read_job: Callable[..., Awaitable[Any]] | None = None
    read_deploy: Callable[..., Awaitable[Any]] | None = None


def ci_providers() -> dict[str, CiProvider]:
    return contributions(__package__, "ci")


def build_server() -> CiProvider | None:
    if not capability_installed(BUILD_SERVER):
        return None
    return next((provider for provider in ci_providers().values() if provider.connect is not None), None)


def provider_states(key: str) -> Mapping[str, str]:
    provider = ci_providers().get(key)
    return provider.states if provider is not None else {}


__all__ = ["CI_FAILED", "CI_RUNNING", "CI_SUCCEEDED", "CI_UNKNOWN", "CiProvider", "build_server", "ci_providers",
           "provider_states"]
