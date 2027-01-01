"""Content handling: a Workspace's action per content kind, its governance alias, its named-entity languages."""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


def _uuid() -> str:
    return str(uuid.uuid4())


class WorkspaceContentHandling(WorkspaceBound, Base):
    __workspace_column__ = "workspace_id"
    __tablename__ = "workspace_content_handling"
    __table_args__ = (UniqueConstraint("workspace_id", "kind", name="uq_workspace_content_handling"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    workspace_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(40), nullable=False)
    action = Column(String(20), nullable=False)
    updated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utc_now)


class WorkspaceContentGovernance(WorkspaceBound, Base):
    __workspace_column__ = "workspace_id"
    __tablename__ = "workspace_content_governance"

    workspace_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    governance_alias = Column(String(120), nullable=False)
    updated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utc_now)


__all__ = ["WorkspaceContentGovernance", "WorkspaceContentHandling"]


class WorkspaceContentNer(WorkspaceBound, Base):
    __workspace_column__ = "workspace_id"
    __tablename__ = "workspace_content_ner"

    workspace_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    # Comma-separated language codes in the order chosen (``de,en``); the named-entity detectors run each in turn.
    languages = Column(String(40), nullable=False)
    updated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utc_now)
