"""Snapshots and agent modes stand below the export package and the revision validation that use them."""

from __future__ import annotations

import hashlib

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import agent_definition_validation, agent_mode
from app.services.agent_definition_snapshot import compute_snapshot_checksum
from app.services.agent_definition_validation import validate_definition_snapshot
from app.services.agent_mode import UnknownAgentModeError, known_agent_mode_keys, require_agent_mode
from app.services.content_checksum import canonical_json, checksum_for_content
from app.services.export_package.core import normalize_import_package_payload
from tests.guards._import_cycles import import_edges, import_time_cycles, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources

SERVICES = "app.services."


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


def _package_targets(index: ModuleIndex, package: str) -> set[str]:
    return {
        package_of(target)
        for module in index.app_modules
        if package_of(module) == package
        for target in import_edges(index, module, module_level_only=False)
    }


@pytest.mark.parametrize(("source", "target"), [
    ("agent_definition_snapshot", "export_package"),
    ("agent_mode", "agent_definition_validation"),
])
def test_the_lower_module_never_imports_its_user(index: ModuleIndex, source: str, target: str) -> None:
    assert SERVICES + target not in _package_targets(index, SERVICES + source)


def test_the_checksum_contract_imports_nothing_from_the_app(index: ModuleIndex) -> None:
    assert import_edges(index, SERVICES + "content_checksum", module_level_only=False) == set()


def test_the_new_direction_loads_without_a_cycle(index: ModuleIndex) -> None:
    assert import_time_cycles(index) == []


def test_stored_checksums_keep_their_value() -> None:
    content = {"b": [1, None], "a": "\u00e4"}
    expected = hashlib.sha256(b'{"a":"\\u00e4","b":[1,null]}').hexdigest()
    assert canonical_json(content) == '{"a":"\\u00e4","b":[1,null]}'
    assert checksum_for_content(content) == compute_snapshot_checksum(snapshot=content) == expected
    package = {"package_type": "agent", "content_json": content, "checksum": expected}
    assert normalize_import_package_payload(package) == ("agent", content, expected)


async def test_writes_and_revision_validation_accept_the_same_modes(db: AsyncSession) -> None:
    assert agent_definition_validation.publishable_agent_type_keys is agent_mode.publishable_agent_type_keys
    assert await agent_mode.publishable_agent_type_keys(db) == known_agent_mode_keys()
    for key in sorted(known_agent_mode_keys()):
        assert (await require_agent_mode(db, key)).key == key
        assert "unknown_agent_type" not in await _issue_codes(db, key)
    with pytest.raises(UnknownAgentModeError):
        await require_agent_mode(db, "self_review")
    assert "unknown_agent_type" in await _issue_codes(db, "self_review")


async def _issue_codes(db: AsyncSession, agent_type: str) -> set[str]:
    snapshot = {"definition": {"name": "Helper", "agent_type": agent_type}, "steps": []}
    return {issue.code for issue in (await validate_definition_snapshot(db, snapshot)).issues}
