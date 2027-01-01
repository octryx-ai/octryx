"""The API and the worker share one explicit graph binding."""

from dataclasses import replace

import pytest

from app import graph_ports as ports
from app.graph_setup import configure_graph_services
from app.services.code_candidates import code_candidates
from app.services.code_decisions import enrich_impact
from app.services.snapshot_graph import after_knowledge_sync


def test_graph_services_are_explicit_and_cannot_be_replaced(monkeypatch):
    monkeypatch.setattr(ports, "_ports", None)
    with pytest.raises(RuntimeError, match="not been configured"):
        ports.graph_ports()
    configure_graph_services()
    configure_graph_services()
    bound = ports.graph_ports()
    assert bound == ports.GraphPorts(after_knowledge_sync, code_candidates, enrich_impact)
    with pytest.raises(RuntimeError, match="already bound"):
        ports.bind_graph_ports(replace(bound, code_candidates=after_knowledge_sync))
    assert ports.graph_ports() is bound
