"""The refusal of a write through a connection that none of the person's roles deliver to."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

POLICY = "work_role"
CODE_CONNECTION = "role_connection_not_granted"
WHO_CAN_CHANGE = "a Workspace admin (Workspace › Roles)"


class DeliveryGrant(Protocol):
    @property
    def roles(self) -> Sequence[Any]:
        ...

    def allows_connection(self, connection_id: str | None) -> bool:
        ...


def role_names(grant: DeliveryGrant) -> str:
    return ", ".join(role.name for role in grant.roles)


def connection_refusal(grant: DeliveryGrant | None, tool_name: str, connection_id: str | None,
                       connection_label: str = "") -> dict[str, Any] | None:
    if grant is None or grant.allows_connection(connection_id):
        return None
    label = connection_label or connection_id or "the default connection"
    message = (f"Your roles in this Workspace ({role_names(grant)}) may not write through the connection "
               f"'{label}'. {WHO_CAN_CHANGE[0].upper()}{WHO_CAN_CHANGE[1:]} can grant it in the role's delivery "
               "connections.")
    return {"error": message, "message": message, "code": CODE_CONNECTION, "state": "needs_configuration",
            "tool_name": tool_name, "policy": POLICY,
            "connection_id": connection_id, "setting": "role › delivery connections",
            "who_can_change": WHO_CAN_CHANGE}


__all__ = ["CODE_CONNECTION", "POLICY", "WHO_CAN_CHANGE", "DeliveryGrant", "connection_refusal", "role_names"]
