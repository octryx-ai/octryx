"""Agent tools of the Knowledge module (contract §7): thin — validate, call the service, render."""

from app.connector_registry import provider_paths

from ._scope import authorized_workspace, failure, knowledge_scope

__all__ = ["authorized_workspace", "failure", "knowledge_scope"]

__path__.extend(provider_paths(__name__))
