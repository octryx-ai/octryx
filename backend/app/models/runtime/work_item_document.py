"""A documentation page a workflow run published for a Work item. One row per Work item and page, so a later run updates
that page instead of creating another."""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now
from .work_persistence_compat import UNNAMED_PAGE_PROVIDER


class WorkItemDocument(WorkspaceBound, Base):
    __workspace_owners__ = {"work_item_id": "work_items"}
    __tablename__ = "work_item_documents"
    # The same page id on another connection or provider instance is another page.
    __table_args__ = (UniqueConstraint("work_item_id", "provider", "connection_id", "instance_url", "page_id",
                                       name="uq_work_item_documents_page_ref"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    work_item_id = Column(String(36), ForeignKey("work_items.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=True, index=True)
    provider = Column(String(40), nullable=False, default=UNNAMED_PAGE_PROVIDER)
    # The connection that served the page: the same space and id on another instance is another page.
    connection_id = Column(String(64), nullable=True)
    # The normalized, non-secret base URL of the provider instance the page lives on.
    instance_url = Column(String(500), nullable=True)
    space_key = Column(String(120), nullable=False)
    page_id = Column(String(64), nullable=False)
    title = Column(String(500), nullable=False)
    url = Column(Text, nullable=True)
    version = Column(Integer, nullable=True)
    run_id = Column(String(36), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)
