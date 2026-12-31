"""An invalid runtime setting cannot select the host, even when fallback is allowed."""

from unittest.mock import AsyncMock, Mock

import pytest

from app.exceptions.base import ExecutionRuntimeUnavailableError
from app.models import SystemConfig
from app.services.execution_runtime import execute_with_runtime, resolve_execution_runtime_config
from app.services.persistent_process_runtime import service as persistent
from app.services.runtime_policy_bundle.service import apply_runtime_policy_bundle

PROVIDER = "execution_runtime_provider"
NETWORK = "execution_runtime_docker_network_mode"
SANDBOX = "execution_runtime_sandbox_mode"


@pytest.mark.parametrize("value", [None, False, 0, "", "  ", "unknown", "legacy", [], {}])
@pytest.mark.parametrize("fallback", [True, False])
async def test_invalid_project_setting_never_dispatches(db, tmp_path, value, fallback):
    db.add(SystemConfig(key="agent." + PROVIDER, value="docker"))
    await db.flush()
    host, docker = AsyncMock(), AsyncMock()
    result = await execute_with_runtime(
        db=db, project_config={PROVIDER: value, "execution_runtime_allow_host_fallback": fallback},
        command=["example"], cwd=tmp_path, workspace_root=tmp_path, timeout_sec=5,
        host_command_fn=host, docker_command_fn=docker, guard_foreign_build=False,
    )
    host.assert_not_called()
    docker.assert_not_called()
    assert result.exit_code is None and result.metadata["refused"] == "invalid_runtime_configuration"
    assert PROVIDER in result.stderr and "unknown" not in result.stderr


@pytest.mark.parametrize("key", [PROVIDER, NETWORK, SANDBOX])
@pytest.mark.parametrize("value", ["", "   ", "unknown"])
async def test_invalid_stored_system_setting_is_not_absent(db, key, value):
    db.add(SystemConfig(key="agent." + key, value=value))
    await db.flush()
    with pytest.raises(ExecutionRuntimeUnavailableError, match=key):
        await resolve_execution_runtime_config(db)


@pytest.mark.parametrize("key", [PROVIDER, NETWORK, SANDBOX])
async def test_active_bundle_cannot_silently_drop_unknown_selector(key):
    config = apply_runtime_policy_bundle({"runtime_policy": {
        "active_environment": "dev", "default_bundle": {PROVIDER: "docker"},
        "environment_bundles": {"dev": {key: "invalid"}},
    }})
    with pytest.raises(ExecutionRuntimeUnavailableError, match=key):
        await resolve_execution_runtime_config(None, project_config=config)


async def test_absent_provider_inherits_and_valid_override_wins(db):
    assert (await resolve_execution_runtime_config(None)).provider == "host"
    db.add(SystemConfig(key="agent." + PROVIDER, value=" Docker "))
    await db.flush()
    assert (await resolve_execution_runtime_config(db, project_config={})).provider == "docker"
    config = await resolve_execution_runtime_config(db, project_config={PROVIDER: " HOST "})
    assert config.provider == "host"
    assert (await resolve_execution_runtime_config(None, project_config={
        "execution_runtime_network_mode": " BRIDGE ",
    })).docker_network_mode == "bridge"


@pytest.mark.parametrize("kind", ["stdio", "pty"])
async def test_invalid_provider_blocks_persistent_processes(db, tmp_path, monkeypatch, kind):
    host, pty, docker = AsyncMock(), Mock(), Mock()
    monkeypatch.setattr(persistent, "_spawn_stdio_host", host)
    monkeypatch.setattr(persistent, "_spawn_pty_host", pty)
    monkeypatch.setattr(persistent, "_build_docker_command", docker)
    args = dict(db=db, project_config={PROVIDER: "bad", "execution_runtime_allow_host_fallback": True},
                cwd=tmp_path, workspace_root=tmp_path)
    with pytest.raises(ExecutionRuntimeUnavailableError, match=PROVIDER):
        if kind == "stdio":
            await persistent.spawn_persistent_stdio_process(command=["example"], **args)
        else:
            await persistent.spawn_persistent_pty_process(shell_command="example", master_fd=0, slave_fd=1, **args)
    for adapter in (host, pty, docker):
        adapter.assert_not_called()


async def test_refused_configuration_is_audited_before_execution(monkeypatch, tmp_path):
    from app.services.execution_runtime import command_audit

    record = AsyncMock()
    monkeypatch.setattr(command_audit, "record", record)
    result = await execute_with_runtime(
        db=None, project_config={PROVIDER: "bad"}, command=["pwd"], cwd=tmp_path, workspace_root=tmp_path,
        timeout_sec=1, host_command_fn=AsyncMock(), docker_command_fn=AsyncMock(),
    )
    assert result.metadata["refused"] == "invalid_runtime_configuration"
    record.assert_awaited_once_with(["pwd"], verdict="refused", where="execute_with_runtime",
                                   reason="invalid_runtime_configuration")


async def test_explicit_null_cannot_enable_inherited_fallback():
    from app.services.execution_runtime.config import _resolve_execution_runtime_config_impl

    key = "execution_runtime_allow_host_fallback"
    config = await _resolve_execution_runtime_config_impl(
        object(), project_config={key: None}, runtime_settings_loader=AsyncMock(return_value={key: True}),
    )
    assert config.allow_host_fallback is False


@pytest.mark.parametrize("provider", ["host", "docker"])
async def test_valid_provider_dispatches_only_to_selected_adapter(tmp_path, provider):
    from app.services.execution_runtime.contracts import ExecutionRuntimeResult

    result = ExecutionRuntimeResult(0, "ok", "", False, {})
    adapters = {name: AsyncMock(return_value=result) for name in ("host", "docker")}
    outcome = await execute_with_runtime(
        db=None, project_config={PROVIDER: provider}, command=["pwd"], cwd=tmp_path, workspace_root=tmp_path,
        timeout_sec=1, host_command_fn=adapters["host"], docker_command_fn=adapters["docker"], guard_foreign_build=False,
    )
    assert outcome.exit_code == 0
    adapters.pop(provider).assert_awaited_once()
    adapters.popitem()[1].assert_not_called()
