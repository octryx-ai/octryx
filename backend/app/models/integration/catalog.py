"""A catalog integration as one Workspace configured it: the manifest it consented to, its settings and permissions."""

from __future__ import annotations

import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


class WorkspaceIntegrationEntry(WorkspaceBound, Base):
    __workspace_column__ = "workspace_id"
    __tablename__ = "workspace_integration_entries"
    __table_args__ = (
        UniqueConstraint("workspace_id", "integration_key", name="uq_workspace_integration_entries_key"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    integration_key = Column(String(80), nullable=False)
    enabled = Column(Boolean, nullable=False, default=False)
    manifest_digest = Column(String(64), nullable=False)
    version = Column(String(40), nullable=False)
    settings_json = Column(JSON, nullable=False, default=dict)
    capabilities_json = Column(JSON, nullable=False)
    permissions_json = Column(JSON, nullable=False, default=list)
    revision = Column(Integer, nullable=False, default=1)  # raised by every change; a writer names the one it read
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)
    updated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


__all__ = ["WorkspaceIntegrationEntry"]
