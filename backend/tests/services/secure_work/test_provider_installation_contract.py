"""The host must consume real contracts and must never redirect saved writes."""

import pytest
from octryx_connectors.contracts import validate_provider

from app.connector_registry import providers
from app.services.workflow_routing import ticket_start


@pytest.mark.parametrize("key", sorted(providers()))
def test_bundled_extensions_are_executable(key):
    spec = providers()[key]
    assert spec.extensions
    validate_provider(spec, f"app.connector_packs.{key}")


def test_pending_write_stays_bound_to_its_original_connector(monkeypatch):
    other = object()
    monkeypatch.setattr(ticket_start, "provider_modules", lambda **kw: {"other": other})
    assert ticket_start.binding() is other
    assert ticket_start.required({"ticket_source": "other"}) is other
    for proposal in ({}, {"ticket_source": "removed"}):
        with pytest.raises(ValueError, match="unavailable"):
            ticket_start.required(proposal)
    assert ticket_start.settled({"state": "dispatching"})["state"] == "uncertain"
