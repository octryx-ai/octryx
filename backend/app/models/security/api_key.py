import uuid

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Numeric, String, Text

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


def uuid_pk() -> str:
    return str(uuid.uuid4())


class APIKey(WorkspaceBound, Base):
    __tablename__ = "api_keys"
    __table_args__ = (
        Index("ix_api_keys_user_id", "user_id"),
        Index("ix_api_keys_project_id", "project_id"),
        Index("ix_api_keys_key_hash", "key_hash", unique=True),
        Index("ix_api_keys_revoked_at", "revoked_at"),
        Index("ix_api_keys_expires_at", "expires_at"),
        Index("ix_api_keys_integration_id", "integration_id"),
    )

    id = Column(String(36), primary_key=True, default=uuid_pk)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=True)
    integration_id = Column(String(36), ForeignKey("workspace_integrations.id"), nullable=True)
    key_hash = Column(String(64), nullable=False, unique=True)
    key_prefix = Column(String(24), nullable=False)
    name = Column(String(160), nullable=False)
    scopes = Column(JSON, default=list, nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class WorkspaceIntegration(WorkspaceBound, Base):
    """Another application acting in one Workspace through its own principal (``principal_user_id``) and keys."""

    __tablename__ = "workspace_integrations"
    __table_args__ = (Index("ix_workspace_integrations_project_id", "project_id"),)

    id = Column(String(36), primary_key=True, default=uuid_pk)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    principal_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, unique=True)
    name = Column(String(160), nullable=False)
    scopes = Column(JSON, default=list, nullable=False)
    created_by_user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    # Where its invocations' callbacks may go, and the secret they are signed with.
    callback_hosts = Column(JSON, default=list, nullable=False, server_default="[]")
    callback_secret_encrypted = Column(Text, nullable=True)
    daily_cost_cap_usd = Column(Numeric(12, 2), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    deleted_at = Column(DateTime, nullable=True)
