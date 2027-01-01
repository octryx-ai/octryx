"""The read contracts over plugin installs: active or disabled, scope, stored token, and who may import whom."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import McpServerRegistration, PluginInstall, Project, SecretAccessAuditLog
from app.models.runtime.plugin_install import SCOPE_PLATFORM, SCOPE_WORKSPACE, STATUS_ACTIVE, STATUS_DISABLED
from app.plugins.mcp.models import MCPServerConfig
from app.services import mcp_activation_runtime as runtime
from app.services.plugin_install_reads import mcp_credential as reads
from app.services.plugin_install_reads.skill_reach import outside_reach, skill_reach
from app.services.plugins import image, mcp_credential
from app.services.secret import set_secret_value
from tests.guards._import_cycles import cycles, package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges
from tests.support.plugins_support import uid

CONTRACT = "app.services.plugin_install_reads"
SKILL, SERVER = "skill-1", "server-1"


class _Sessions:
    def __init__(self, live: MCPServerConfig | None = None):
        self.live, self.ended = live, []

    def get_server(self, name: str) -> MCPServerConfig | None:
        return self.live

    def unregister_server(self, name: str) -> None:
        self.live = None
        self.ended.append(name)


async def _workspace(db) -> str:
    workspace = Project(id=uid(), name=f"ws-{uid()[:6]}", is_active=True, config={})
    db.add(workspace)
    await db.flush()
    return workspace.id


async def _install(db, workspace_id: str | None, *, status: str = STATUS_ACTIVE, source: str = "image",
                   key: str = "acme.mailbox") -> PluginInstall:
    row = PluginInstall(plugin_key=key, name="Mailbox", version="0.1.0", publisher="ACME",
                        scope=SCOPE_WORKSPACE if workspace_id else SCOPE_PLATFORM,
                        scope_key=workspace_id or "platform", workspace_id=workspace_id, status=status,
                        source_json={"kind": source}, package_digest="d", consent_digest="d", manifest_json={},
                        contributions_json=[{"kind": "skill", "id": SKILL, "key": "s"},
                                            {"kind": "mcp_server", "id": SERVER, "key": "m"}])
    db.add(row)
    await db.flush()
    return row


async def _store(db, install: PluginInstall, value: str) -> None:
    await set_secret_value(db, tool_name=reads.TOOL, field_name=install.id, project_id=install.workspace_id, value=value)
    await db.flush()


def _registration() -> McpServerRegistration:
    return McpServerRegistration(id=SERVER, name="acme-mailbox", revision=3, is_active=True)


@pytest.mark.asyncio
async def test_a_skill_reaches_only_the_workspaces_with_an_active_install(db):
    active, disabled, other = [await _workspace(db) for _ in range(3)]
    await _install(db, None)  # the image's own part grants nothing
    assert await skill_reach(db) == {SKILL: set()}
    await _install(db, active)
    await _install(db, disabled, status=STATUS_DISABLED)
    found = await skill_reach(db)
    assert found == {SKILL: {active}}
    assert [outside_reach(found, SKILL, workspace) for workspace in (active, disabled, other, None)] == [
        False, True, True, True]
    assert outside_reach(found, "no-plugin-skill", None) is False


@pytest.mark.asyncio
async def test_an_uploaded_platform_install_reaches_every_workspace_only_while_active(db):
    row = await _install(db, None, source="upload")
    assert await skill_reach(db) == {SKILL: None}
    assert outside_reach({SKILL: None}, SKILL, None) is False
    row.status = STATUS_DISABLED
    await db.flush()
    assert await skill_reach(db) == {SKILL: set()}


@pytest.mark.asyncio
async def test_only_an_active_image_activation_of_the_same_workspace_serves_the_server(db):
    first, second = await _workspace(db), await _workspace(db)
    assert await reads.image_server(db, SERVER) is False
    await _install(db, None)
    mine = await _install(db, first)
    await _install(db, second, source="upload")
    assert await reads.image_server(db, SERVER) is True
    assert await reads.image_server(db, "server-2") is False
    assert (await reads.serving_activation(db, SERVER, first)).id == mine.id
    assert await reads.serving_activation(db, SERVER, second) is None  # not from the image
    mine.status = STATUS_DISABLED
    await db.flush()
    assert await reads.serving_activation(db, SERVER, first) is None


@pytest.mark.asyncio
async def test_each_activation_sends_only_its_own_token_and_the_read_is_audited(db):
    first, second = await _workspace(db), await _workspace(db)
    await _install(db, None)
    for workspace, token in ((first, "token-first"), (second, "token-second")):
        await _store(db, await _install(db, workspace), token)
    await db.commit()
    base = MCPServerConfig(name="acme-mailbox", command="", headers={"X-Kept": "1"})
    for workspace, token in ((first, "token-first"), (second, "token-second")):
        credential = await runtime.activation_credential(db, _registration(), workspace, _Sessions())
        config = await runtime.credentialed_config(db, base, credential)
        assert config.name == f"acme-mailbox@{workspace}"
        assert config.headers == {"X-Kept": "1", "Authorization": f"Bearer {token}"}
        assert token not in repr(credential) and token not in str(config.metadata)
    assert base.headers == {"X-Kept": "1"}
    await db.commit()
    purposes = (await db.execute(select(SecretAccessAuditLog.purpose))).scalars().all()
    assert purposes.count(reads.PURPOSE) == 2


@pytest.mark.asyncio
async def test_a_disabled_activation_or_missing_token_ends_the_session_and_refuses_by_name(db):
    workspace = await _workspace(db)
    assert await runtime.activation_credential(db, _registration(), workspace, _Sessions()) is None  # no plugin server
    await _install(db, None)
    install = await _install(db, workspace)
    for prepare in ("no token", "disabled"):
        if prepare == "disabled":
            await _store(db, install, "token")
            install.status = STATUS_DISABLED
            await db.flush()
        sessions = _Sessions(MCPServerConfig(name=f"acme-mailbox@{workspace}", command=""))
        with pytest.raises(HTTPException) as refused:
            await runtime.activation_credential(db, _registration(), workspace, sessions)
        assert refused.value.status_code == 409 and runtime.CREDENTIAL_MISSING in refused.value.detail
        assert sessions.ended == [f"acme-mailbox@{workspace}"]


def test_the_plugin_package_keeps_its_public_names():
    for name in reads.__all__:
        assert name in mcp_credential.__all__ and getattr(mcp_credential, name) is getattr(reads, name)
    assert image.SOURCE_KIND == "image"


def test_the_contract_is_on_no_import_cycle_and_the_back_edges_are_gone():
    graph, _private = python_edges(index_sources(app_sources()))
    assert package_of(f"{CONTRACT}.source") == CONTRACT
    assert graph[CONTRACT] == {"app.models", "app.services.secret"}
    assert not any(CONTRACT in component for component in cycles(graph))
    for source in ("app.services.mcp_activation_runtime", "app.services.skill_catalog"):
        assert CONTRACT in graph[source] and "app.services.plugins" not in graph[source]
