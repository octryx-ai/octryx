"""Bind the application adapters once at the API and worker entry points."""

from .graph_ports import GraphPorts, bind_graph_ports


def configure_graph_services() -> None:
    from .services.code_candidates import code_candidates  # noqa: PLC0415
    from .services.code_decisions import enrich_impact  # noqa: PLC0415
    from .services.snapshot_graph import after_knowledge_sync  # noqa: PLC0415

    bind_graph_ports(GraphPorts(after_knowledge_sync, code_candidates, enrich_impact))
