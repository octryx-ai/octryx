"""Publish only complete infrastructure providers with their extra credential checks."""
from octryx_connectors.provider import resolve

from app.connector_registry import providers

from .mcp_infra_tools import ACCESS_RULES


def register_infrastructure(server, call, available):
    for spec in sorted((providers()[key] for key in ACCESS_RULES), key=lambda entry: entry.knowledge_order):
        if spec.registration and spec.mcp and set(spec.mcp) <= available.keys():
            resolve(spec.registration)(server, call)
