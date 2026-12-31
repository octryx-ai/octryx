"""Who the database reads on behalf of: a person (:func:`as_viewer`, the request's private-Workspace gate) or
audited platform maintenance (:func:`platform_maintenance`). With neither, reads of Workspace-bound rows fail."""

from __future__ import annotations

import sys
from contextvars import Token

from ...data_viewer import (
    DataViewer,
    PlatformMaintenance,
    RequestScope,
    Viewer,
    ViewerNotSetError,
    as_viewer,
    background_viewer,
    bind_request_viewer,
    current_viewer,
    reading_as,
    request_scope,
    reset_viewer,
    run_as,
    set_viewer,
)

AUDIT_ACTION = "platform.maintenance_read"
PLATFORM_PRINCIPAL_ID = "platform-maintenance"


def _caller(depth: int) -> str:
    frame = sys._getframe(depth)
    return f"{frame.f_globals.get('__name__', '?')}.{frame.f_code.co_name}"


class PlatformMaintenanceAuditError(RuntimeError):
    pass


class platform_maintenance:  # noqa: N801 - used like the context manager functions next to it
    """Reads every Workspace, private ones included. Pinned call sites only (``tests/guards``); entered only once
    its audit row is committed."""

    def __init__(self, reason: str) -> None:
        self.state = PlatformMaintenance(reason=reason, caller=_caller(2))
        self._token: Token | None = None

    async def __aenter__(self) -> PlatformMaintenance:
        actor = current_viewer()
        try:
            await _audit(self.state, actor.user_id if isinstance(actor, Viewer) else None)
        except Exception as error:
            raise PlatformMaintenanceAuditError(
                f"platform maintenance refused: its audit row was not written (reason={self.state.reason!r})"
            ) from error
        self._token = set_viewer(self.state)
        return self.state

    async def __aexit__(self, *_exc) -> None:
        from ...db.read_filter import forget_maintenance_rows  # noqa: PLC0415 - naming a viewer loads no database

        reset_viewer(self._token)
        forget_maintenance_rows(self.state)


async def _audit(state: PlatformMaintenance, actor_user_id: str | None) -> None:
    from ...db import core as db_core  # noqa: PLC0415
    from ...models import AuditLog, User  # noqa: PLC0415

    user_id = actor_user_id or PLATFORM_PRINCIPAL_ID
    # A session of its own, committed before the bypass starts: a rollback of the caller's work keeps the record.
    async with db_core.async_session_factory() as db:
        if actor_user_id is None and await db.get(User, PLATFORM_PRINCIPAL_ID) is None:
            db.add(User(id=PLATFORM_PRINCIPAL_ID, username=PLATFORM_PRINCIPAL_ID,
                        email=f"{PLATFORM_PRINCIPAL_ID}@octryx.local", password_hash="disabled-system-principal",
                        auth_source="system", account_type="system", display_name="Platform maintenance",
                        is_active=False))
        db.add(AuditLog(user_id=user_id, action=AUDIT_ACTION, resource_type="data_access",
                        resource_id=state.reason[:200], details={"reason": state.reason, "caller": state.caller}))
        await db.commit()


__all__ = [
    "AUDIT_ACTION", "PLATFORM_PRINCIPAL_ID", "DataViewer", "PlatformMaintenance", "PlatformMaintenanceAuditError",
    "RequestScope", "Viewer",
    "ViewerNotSetError", "as_viewer", "background_viewer", "bind_request_viewer", "current_viewer",
    "platform_maintenance", "reading_as", "request_scope", "reset_viewer", "run_as", "set_viewer",
]
