"""Core documentation modules own no provider code: without the provider each callable path refuses clearly."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.workflow_runs.documentation import (
    knowledge,
    knowledge_proof,
    publication_card,
    target,
    write_intent,
)
from app.services.workflow_runs.platform.dispatch import CLASS_NOT_CONFIGURED

_CORE = Path(knowledge.__file__).parent
_PROVIDER_FILES = ("publication_reservation", "publication_source", "serving_connection")


@pytest.fixture
def absent(monkeypatch):
    monkeypatch.setattr(target, "providers", dict)


@pytest.mark.parametrize("module", _PROVIDER_FILES)
def test_provider_files_come_from_the_provider_package(module):
    spec = find_spec(f"app.services.workflow_runs.documentation.{module}")
    assert spec is not None and Path(spec.origin).parent != _CORE
    assert not (_CORE / f"{module}.py").exists()


@pytest.mark.asyncio
async def test_without_the_provider_no_connection_serves_a_space(absent):
    with pytest.raises(target.ConnectionUnavailableError) as refused:
        await target.served_page(None, SimpleNamespace(project_id="p"), "DOCS")
    assert refused.value.code == "connector_not_installed"
    assert target._space_allowed({"confluence_allowed_spaces": ["DOCS"]}, "DOCS") is False


@pytest.mark.asyncio
async def test_without_the_provider_nothing_is_reserved_or_hashed(absent):
    with pytest.raises(write_intent.PublicationIntentError) as refused:
        await write_intent.reserve_publication_intent(None, SimpleNamespace(id="r"))
    assert refused.value.code == "needs_configuration"
    with pytest.raises(write_intent.PublicationIntentError):
        write_intent.publication_body_hash("<p>x</p>")
    outcome = await write_intent.reserve_publication_action(None, SimpleNamespace(id="r"))
    assert not outcome.ok and outcome.failure_class == "needs_configuration"


@pytest.mark.asyncio
async def test_without_the_provider_the_source_is_never_read(absent):
    outcome = await knowledge.sync_published_version(None, SimpleNamespace(id="r"))
    assert not outcome.ok and outcome.failure_class == CLASS_NOT_CONFIGURED
    page = {"space_key": "DOCS", "instance": "https://docs.example.test/wiki", "connection_id": "c"}
    assert knowledge_proof.publication_pin(page)(None) == knowledge_proof.REASON_SOURCE_INSTANCE


def _blockers(**changes):
    known = {"criteria": [{"id": "AC1"}], "reserved_title": "Fees", "title": "Fees", "unlinked": False,
             "no_audience": False}
    return publication_card._blockers(**{**known, **changes})


def test_the_card_names_each_blocker_in_order():
    assert _blockers() == []
    found = _blockers(criteria=[], title="Totals", unlinked=True, no_audience=True)
    assert [text.split(" ", 2)[1] for text in found] == ["human-confirmed", "reserved", "page", "audience"]
