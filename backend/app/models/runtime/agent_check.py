"""An agent check defined in the platform: a rule in words, run by the review bot on every matching pull request and
reported as its own status check. Each change is a new version; four eyes approve it."""

import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


def uuid_pk():
    return "ack_" + uuid.uuid4().hex


class AgentCheck(WorkspaceBound, Base):
    __workspace_column__ = "workspace_id"
    __tablename__ = "agent_checks"
    __table_args__ = (UniqueConstraint("workspace_id", "key", "version", name="uq_agent_checks_version"),)

    id = Column(String(40), primary_key=True, default=uuid_pk)
    workspace_id = Column(String(36), nullable=False, index=True)
    key = Column(String(60), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1)
    name = Column(String(120), nullable=False)
    rule = Column(Text, nullable=False)
    scope = Column(JSON, nullable=False, default=dict)
    severity = Column(String(20), nullable=False, default="warning")
    state = Column(String(20), nullable=False, default="proposed", index=True)
    enabled = Column(Boolean, nullable=False, default=True)
    author = Column(JSON, nullable=False, default=dict)
    edits = Column(JSON, nullable=False, default=list)
    decision = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now, index=True)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)


def team_uuid_pk():
    return "atk_" + uuid.uuid4().hex


# A team's agent check: the same rule, run in every Workspace the team is linked to; its owners and admins decide.
class TeamAgentCheck(Base):
    __tablename__ = "team_agent_checks"
    __table_args__ = (UniqueConstraint("team_id", "key", "version", name="uq_team_agent_checks_version"),)

    id = Column(String(40), primary_key=True, default=team_uuid_pk)
    team_id = Column(String(36), ForeignKey("teams.id"), nullable=False, index=True)
    key = Column(String(60), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1)
    name = Column(String(120), nullable=False)
    rule = Column(Text, nullable=False)
    scope = Column(JSON, nullable=False, default=dict)
    severity = Column(String(20), nullable=False, default="warning")
    state = Column(String(20), nullable=False, default="proposed", index=True)
    enabled = Column(Boolean, nullable=False, default=True)
    author = Column(JSON, nullable=False, default=dict)
    edits = Column(JSON, nullable=False, default=list)
    decision = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now, index=True)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)
