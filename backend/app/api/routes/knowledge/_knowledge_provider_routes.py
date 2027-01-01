"""Mounts the Knowledge routes the installed source providers bring; without its provider a route does not exist."""

from __future__ import annotations

from fastapi import APIRouter

from ....services.knowledge.sources.sync.kinds import KINDS


def include_connector_routes(router: APIRouter) -> None:
    for entry in KINDS.values():
        if entry.connector_routes is not None:
            router.include_router(entry.connector_routes())


def include_workspace_routes(router: APIRouter) -> None:
    for entry in KINDS.values():
        if entry.workspace_routes is not None:
            router.include_router(entry.workspace_routes())


__all__ = ["include_connector_routes", "include_workspace_routes"]
