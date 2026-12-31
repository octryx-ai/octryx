"""Contract of ``configured_runtimes``: the Workspace's stored settings bound the platform's runtimes.
Everything runs for real on stored rows (view, resolver, assignment filter); nothing is patched."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, update

from app.models import (
    ControlPlaneConfig,
    ControlPlaneRuntimeTarget,
    Project,
    WorkspaceCapabilityBinding,
    WorkspacePolicy,
)
from app.services.control_plane_service import resolve_control_plane_runtimes
from app.services.workspace_composition.runtime_choice import configured_runtimes
from app.services.workspace_composition.service import sync_workspace_runtime_catalog_bindings
from tests.model_gateway.conftest import gateway_provider


@pytest.fixture
async def targets(db) -> tuple[str, str]:
    # Exactly two active platform runtimes, t1 before t2.
    await db.execute(update(ControlPlaneRuntimeTarget).values(is_active=False))
    config = (await db.execute(select(ControlPlaneConfig))).scalars().first()
    provider = gateway_provider(name=f"gateway-{uuid.uuid4().hex[:6]}")
    db.add(provider)
    await db.flush()
    rows = [
        ControlPlaneRuntimeTarget(id=str(uuid.uuid4()), config_id=config.id, provider_id=provider.id,
                                  model_id=f"model-t{priority}", priority=priority, is_active=True)
        for priority in (1, 2)
    ]
    db.add_all(rows)
    await db.commit()
    return rows[0].id, rows[1].id


async def _workspace(db, mode: str, *selected: str, default: str | None = None) -> str:
    project = Project(id=str(uuid.uuid4()), name=f"ws-{uuid.uuid4().hex[:6]}", config={}, is_active=True)
    db.add(project)
    await db.flush()
    db.add(WorkspacePolicy(
        workspace_id=project.id,
        runtime_policy={"runtime_assignment_mode": mode},
        default_bindings={"runtime": f"runtime-target:{default}"} if default else {},
    ))
    # The catalog sync stores one disabled binding per active runtime; selecting a runtime enables its binding.
    await sync_workspace_runtime_catalog_bindings(db, workspace_id=project.id)
    enabled = await db.execute(
        update(WorkspaceCapabilityBinding)
        .where(WorkspaceCapabilityBinding.workspace_id == project.id,
               WorkspaceCapabilityBinding.source_entity_id.in_(selected))
        .values(is_enabled=True)
    )
    assert enabled.rowcount == len(selected)
    await db.commit()
    return project.id


async def _target_ids(db, project_id: str | None) -> list[str]:
    return [runtime["target_id"] for runtime in await configured_runtimes(db, project_id,
                                                                          resolve=resolve_control_plane_runtimes)]


@pytest.mark.asyncio
async def test_selected_only_returns_only_the_selected_runtime(db, targets):
    _t1, t2 = targets
    project_id = await _workspace(db, "selected_only", t2)

    runtimes = await configured_runtimes(db, project_id, resolve=resolve_control_plane_runtimes)

    assert [(runtime["target_id"], runtime["model"]) for runtime in runtimes] == [(t2, "model-t2")]


@pytest.mark.asyncio
async def test_selected_only_without_a_selection_returns_nothing(db, targets):
    project_id = await _workspace(db, "selected_only")
    assert await _target_ids(db, None) == list(targets), "the platform itself has runtimes to offer"
    assert await _target_ids(db, project_id) == []


@pytest.mark.asyncio
async def test_selected_only_with_every_runtime_keeps_the_platform_order(db, targets):
    t1, t2 = targets
    assert await _target_ids(db, await _workspace(db, "selected_only", t2, t1)) == [t1, t2]


@pytest.mark.asyncio
async def test_all_installed_ignores_the_selection(db, targets):
    t1, t2 = targets
    assert await _target_ids(db, await _workspace(db, "all_installed", t2)) == [t1, t2]


@pytest.mark.asyncio
async def test_a_call_without_a_workspace_uses_the_platform_runtimes(db, targets):
    await _workspace(db, "selected_only", targets[1])
    assert await _target_ids(db, None) == list(targets)


@pytest.mark.asyncio
async def test_the_selection_of_one_workspace_never_reaches_another(db, targets):
    t1, t2 = targets
    first = await _workspace(db, "selected_only", t1)
    second = await _workspace(db, "selected_only", t2)
    empty = await _workspace(db, "selected_only")
    unrestricted = await _workspace(db, "all_installed")

    assert await _target_ids(db, first) == [t1]
    assert await _target_ids(db, second) == [t2]
    assert await _target_ids(db, empty) == []
    assert await _target_ids(db, unrestricted) == [t1, t2]


@pytest.mark.asyncio
async def test_an_inactive_selected_runtime_is_not_replaced_by_another(db, targets):
    t1, t2 = targets
    project_id = await _workspace(db, "selected_only", t2)
    await db.execute(
        update(ControlPlaneRuntimeTarget).where(ControlPlaneRuntimeTarget.id == t2).values(is_active=False))
    await db.commit()

    assert await _target_ids(db, None) == [t1], "the unselected runtime is still available"
    assert await _target_ids(db, project_id) == []


@pytest.mark.asyncio
async def test_a_hidden_binding_does_not_select_its_runtime(db, targets):
    t1, t2 = targets
    project_id = await _workspace(db, "selected_only", t1, t2)
    await db.execute(
        update(WorkspaceCapabilityBinding)
        .where(WorkspaceCapabilityBinding.workspace_id == project_id,
               WorkspaceCapabilityBinding.source_entity_id == t1)
        .values(binding_status="hidden")
    )
    await db.commit()

    assert await _target_ids(db, project_id) == [t2]


@pytest.mark.asyncio
async def test_the_workspace_default_leads_but_never_widens_the_selection(db, targets):
    t1, t2 = targets
    assert await _target_ids(db, await _workspace(db, "selected_only", t1, t2, default=t2)) == [t2, t1]
    # The default's own binding is not enabled: it neither leads nor enters the list.
    assert await _target_ids(db, await _workspace(db, "selected_only", t2, default=t1)) == [t2]
