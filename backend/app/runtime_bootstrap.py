"""Builds and installs the platform runtime; only process entry points call this."""

from __future__ import annotations

from .runtime_lifecycle import (
    InstalledRuntime,
    get_platform_runtime,
    install_platform_runtime,
    platform_runtime_installed,
)
from .runtime_setup import build_platform_runtime
from .services.integration_catalog.registry import IntegrationProvider, install_integrations
from .services.workflow_runs.review.checks import ReviewChecksFactory


def bootstrap_platform_runtime(session_factory: object, *,
                               review_checks: ReviewChecksFactory | None = None,
                               integrations: tuple[IntegrationProvider, ...] = ()) -> InstalledRuntime:
    # ``python -m app.main`` loads the module twice (``__main__`` and ``app.main``): the second load gets the first
    # runtime, never a parallel one.
    if platform_runtime_installed():
        if review_checks is not None or integrations:
            raise RuntimeError("Runtime already installed. Configure review checks and integrations on first boot.")
        return get_platform_runtime(session_factory)
    install_integrations(integrations)
    options = {} if review_checks is None else {"review_checks": review_checks}
    runtime = build_platform_runtime(session_factory, **options)
    install_platform_runtime(runtime)
    return runtime
