"""The gates a router carries before the host includes it."""

from __future__ import annotations

from fastapi import APIRouter

from .admin_surface_gate import with_admin_surface_gate
from .private_workspace_gate import with_private_workspace_gate


def with_request_gates(router: APIRouter) -> APIRouter:
    # The order matters: the viewer is bound first, then the admin gate runs, then the Workspace gate.
    return with_private_workspace_gate(with_admin_surface_gate(router))


__all__ = ["with_request_gates"]
