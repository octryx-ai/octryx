"""The write check a tool call's caller brings along for the connection the call was routed to."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from .metadata import get_tool_definition_metadata

READ_RISK = "read"
CODE_GRANT_INVALID = "work_role_grant_invalid"


def is_write_tool(tool_name: str) -> bool:
    return str(get_tool_definition_metadata(tool_name).risk or "").strip().lower() != READ_RISK


@runtime_checkable
class ConnectionWriteAccess(Protocol):
    # What ``ToolContext.work_role_grant`` answers; ``None``: the call may use the connection.

    def connection_write_refusal(
        self, tool_name: str, connection_id: str | None, connection_label: str = ""
    ) -> dict[str, Any] | None:
        ...


def connection_write_refusal(
    context: Any, tool_name: str, connection_id: str | None, connection_label: str = ""
) -> dict[str, Any] | None:
    access = getattr(context, "work_role_grant", None)
    if access is None:
        return None  # nothing narrows this call (role switch off, platform admin, no chat)
    if not _can_answer(access):
        return _invalid_grant(tool_name, connection_id, connection_label) if is_write_tool(tool_name) else None
    answer = access.connection_write_refusal(tool_name, connection_id, connection_label)
    if answer is None or isinstance(answer, dict):
        return answer
    return _invalid_grant(tool_name, connection_id, connection_label)


def _can_answer(access: Any) -> bool:
    # The protocol check only sees that the name exists; on a class the arguments would shift by one.
    return (not isinstance(access, type) and isinstance(access, ConnectionWriteAccess)
            and callable(access.connection_write_refusal))


def _invalid_grant(tool_name: str, connection_id: str | None, connection_label: str) -> dict[str, Any]:
    label = connection_label or connection_id or "the default connection"
    message = (f"The work role grant of this call could not be evaluated, so '{tool_name}' may not write through "
               f"the connection '{label}'. Nothing ran.")
    return {"error": message, "message": message, "code": CODE_GRANT_INVALID, "state": "denied",
            "tool_name": tool_name, "policy": "work_role", "connection_id": connection_id}


__all__ = ["CODE_GRANT_INVALID", "ConnectionWriteAccess", "connection_write_refusal", "is_write_tool"]
