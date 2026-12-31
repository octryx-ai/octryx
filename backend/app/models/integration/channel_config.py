import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


class ChannelConfig(WorkspaceBound, Base):
    __tablename__ = "channel_configs"

    id = Column(Integer, primary_key=True, index=True)
    plugin_id = Column(String, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=True, index=True)
    enabled = Column(Boolean, default=False, nullable=False)
    config = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return (
            f"<ChannelConfig(id={self.id}, plugin_id='{self.plugin_id}', name='{self.name}', enabled={self.enabled})>"
        )


KIND_TEAMS_CHANNEL = "teams_channel"


class FlowPostTarget(WorkspaceBound, Base):
    """Where a flow may post: a Teams channel a person bound to a Workspace by mentioning the Octryx bot in it."""

    __tablename__ = "flow_post_targets"
    __table_args__ = (UniqueConstraint("project_id", "reference", name="uq_flow_post_targets_reference"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    kind = Column(String(30), nullable=False, default=KIND_TEAMS_CHANNEL)
    name = Column(String(200), nullable=False)
    # The bot's conversation reference: "thread|serviceUrl|tenantId|teamId|channelId" (a new thread per post).
    reference = Column(String(700), nullable=False)
    channel_config_id = Column(Integer, ForeignKey("channel_configs.id"), nullable=True, index=True)
    # Who bound it from inside the channel; a flow that posts only here is that person's own to publish.
    owner_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    classification_ceiling = Column(String(40), nullable=False, default="internal")
    created_at = Column(DateTime, default=utc_now, nullable=False)
    deleted_at = Column(DateTime, nullable=True)
