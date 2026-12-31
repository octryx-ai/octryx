"""Dated per-day facts of a Workspace's team, written at event time as increments (``observability.team_facts``):
the work per person and customer, and the outcome of delivered changes. Keys only, never names."""

import uuid

from sqlalchemy import BigInteger, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


def _uuid() -> str:
    return str(uuid.uuid4())


class TeamFactDaily(WorkspaceBound, Base):
    __tablename__ = "team_facts_daily"
    __table_args__ = (UniqueConstraint("project_id", "day", "subject_kind", "subject_key", "item_kind",
                                       name="uq_team_facts_daily_key"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    day = Column(Date, nullable=False, index=True)
    subject_kind = Column(String(20), nullable=False)  # person | customer (an organisation) | requester | team
    subject_key = Column(String(200), nullable=False)
    item_kind = Column(String(60), nullable=False, default="", server_default="")
    opened = Column(Integer, nullable=False, default=0, server_default="0")
    closed = Column(Integer, nullable=False, default=0, server_default="0")
    blocked = Column(Integer, nullable=False, default=0, server_default="0")
    cycle_seconds_sum = Column(BigInteger, nullable=False, default=0, server_default="0")
    cycle_count = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)


class OutcomeFactDaily(WorkspaceBound, Base):
    __tablename__ = "outcome_facts_daily"
    __table_args__ = (UniqueConstraint("project_id", "day", "epic_key", "repository",
                                       name="uq_outcome_facts_daily_key"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    day = Column(Date, nullable=False, index=True)
    epic_key = Column(String(120), nullable=False, default="", server_default="")
    repository = Column(String(300), nullable=False, default="", server_default="")
    merged = Column(Integer, nullable=False, default=0, server_default="0")
    first_pass_merged = Column(Integer, nullable=False, default=0, server_default="0")
    merged_after_rounds_1 = Column(Integer, nullable=False, default=0, server_default="0")
    merged_after_rounds_2 = Column(Integer, nullable=False, default=0, server_default="0")
    merged_after_rounds_3 = Column(Integer, nullable=False, default=0, server_default="0")
    merged_after_rounds_4plus = Column(Integer, nullable=False, default=0, server_default="0")
    review_rounds_sum = Column(Integer, nullable=False, default=0, server_default="0")
    lead_seconds_sum = Column(BigInteger, nullable=False, default=0, server_default="0")
    # Kept apart, never summed: API dollars actually paid, and seat use priced at the API list price.
    cost_api_usd_sum = Column(Numeric(14, 4), nullable=False, default=0, server_default="0")
    cost_seat_equivalent_usd_sum = Column(Numeric(14, 4), nullable=False, default=0, server_default="0")
    reverted = Column(Integer, nullable=False, default=0, server_default="0")
    checks_first_reports = Column(Integer, nullable=False, default=0, server_default="0")
    checks_first_green = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)


class TeamFactSalt(WorkspaceBound, Base):
    __tablename__ = "team_facts_salts"

    # One random salt per Workspace for the facts' pseudonyms; no route returns it.
    project_id = Column(String(36), ForeignKey("projects.id"), primary_key=True)
    salt = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=utc_now)


__all__ = ["OutcomeFactDaily", "TeamFactDaily", "TeamFactSalt"]
