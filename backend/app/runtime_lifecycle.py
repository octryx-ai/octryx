"""Holds this process's platform runtime; an entry point builds and installs it (``runtime_bootstrap``)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from .services.device_contracts.workflows import DeviceWorkflows
    from .services.session_execution.host import SessionHost
    from .services.workflow_run_contracts.actions import WorkflowActions


class InstalledRuntime(Protocol):
    async_session_factory: Any
    task_scheduler: Any
    workflow_actions: WorkflowActions
    sessions: SessionHost
    device_workflows: DeviceWorkflows

    async def startup(self) -> None: ...

    async def shutdown(self) -> None: ...

    async def health_checks(self, *, app_version: str) -> dict[str, object]: ...

    async def metrics_payload(self) -> str: ...


class PlatformRuntimeNotInstalledError(RuntimeError):
    pass


_platform_runtime: InstalledRuntime | None = None


def install_platform_runtime(runtime: InstalledRuntime) -> None:
    global _platform_runtime
    if _platform_runtime is not None and _platform_runtime is not runtime:
        raise RuntimeError("Another platform runtime is already installed in this process")
    _platform_runtime = runtime


def platform_runtime_installed() -> bool:
    return _platform_runtime is not None


def get_platform_runtime(session_factory: object | None = None) -> InstalledRuntime:
    if _platform_runtime is None:
        raise PlatformRuntimeNotInstalledError("No platform runtime is installed in this process")
    if session_factory is not None:
        _set_runtime_session_factory(_platform_runtime, session_factory)
    return _platform_runtime


def get_task_scheduler() -> Any:
    return get_platform_runtime().task_scheduler


def find_task_scheduler() -> Any | None:
    # For signals to a local scheduler only: the database row already carries the decision for other processes.
    return get_task_scheduler() if platform_runtime_installed() else None


def set_runtime_session_factory(session_factory: object) -> InstalledRuntime:
    runtime = get_platform_runtime()
    _set_runtime_session_factory(runtime, session_factory)
    return runtime


def replace_platform_runtime_for_tests(runtime: InstalledRuntime | None) -> None:
    global _platform_runtime
    _platform_runtime = runtime


def _set_runtime_session_factory(runtime: InstalledRuntime, session_factory: object) -> None:
    runtime.async_session_factory = session_factory
    runtime.task_scheduler.set_session_factory(session_factory)
