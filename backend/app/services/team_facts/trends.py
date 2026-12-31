"""Team trends read only from the dated team facts: load per person and requests per customer organisation (or
requester) by week, and this month against the last; names come from the Workspace's Work items when shown."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, WorkItem
from ...models.runtime.team_facts import TeamFactDaily, TeamFactSalt
from ...models.runtime.trigger_work_items import desk_projects, item_organization, item_source
from ...time_utils import utc_now
from .store import customer_key_of, person_key_of
from .work_items import TEAM

DEFAULT_WEEKS = 12
MAX_WEEKS = 26
MAX_SUBJECTS = 10
MONTH_DAYS = 30
PERSON, CUSTOMER, REQUESTER = "person", "customer", "requester"
# A change worth a line in a brief: at least this many requests now, and at least twice (or half) the month before.
RISE_MIN_REQUESTS = 3
RISE_FACTOR = 2
COUNTERS = ("opened", "closed", "blocked", "cycle_seconds_sum", "cycle_count")
_SUMS = [func.coalesce(func.sum(getattr(TeamFactDaily, name)), 0).label(name) for name in COUNTERS]


def week_starts(weeks: int, today: date | None = None) -> list[date]:
    today = today or utc_now().date()
    first = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    return [first + timedelta(weeks=index) for index in range(weeks)]


async def _daily(db: AsyncSession, workspace_id: str, since: date, until: date | None = None) -> list[Any]:
    query = (select(TeamFactDaily.subject_kind, TeamFactDaily.subject_key, TeamFactDaily.day, *_SUMS)
             .where(TeamFactDaily.project_id == workspace_id, TeamFactDaily.day >= since)
             .group_by(TeamFactDaily.subject_kind, TeamFactDaily.subject_key, TeamFactDaily.day))
    if until is not None:
        query = query.where(TeamFactDaily.day <= until)
    return list((await db.execute(query)).mappings().all())


def _display(row: Any, role: str) -> str:
    people = dict(dict(row.source_fields_json or {}).get("people") or {})
    shown = dict(people.get(role) or {}) if isinstance(people.get(role), dict) else {}
    return str(shown.get("display") or getattr(row, role) or "")


async def subject_labels(db: AsyncSession, workspace_id: str, since: datetime) -> dict[tuple[str, str], str]:
    # Recomputes the keys of the people and customers on the Workspace's recent items; nothing named is stored.
    salt = await db.get(TeamFactSalt, workspace_id)
    if salt is None:
        return {}
    secret, desk = bytes.fromhex(salt.salt), desk_projects(await db.get(Project, workspace_id))
    rows = (await db.execute(select(
        WorkItem.source_type, WorkItem.source_project_key, WorkItem.assignee, WorkItem.reporter,
        WorkItem.source_fields_json).where(WorkItem.project_id == workspace_id, WorkItem.updated_at >= since,
                                           or_(WorkItem.assignee.is_not(None), WorkItem.reporter.is_not(None))))).all()
    labels: dict[tuple[str, str], str] = {}
    for found in rows:
        row = SimpleNamespace(**found._mapping)
        source, external = item_source(row, desk)
        if row.assignee:
            labels[(PERSON, person_key_of(secret, source, display=row.assignee))] = _display(row, "assignee")
        organization = item_organization(row) if external else None
        if organization:
            key = customer_key_of(secret, source, organisation_id=organization.get("id"),
                                  organisation_name=organization.get("name"))
            labels[(CUSTOMER, key)] = str(organization.get("name") or organization.get("id"))
        elif external and row.reporter:
            labels[(REQUESTER, customer_key_of(secret, source, requester=row.reporter))] = _display(row, "reporter")
    return labels


def _weekly(rows: list[Any], weeks: list[date]) -> dict[tuple[str, str], dict[str, Any]]:
    series: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        into = series.setdefault((row["subject_kind"], row["subject_key"]), {
            "opened": [0] * len(weeks), "closed": [0] * len(weeks), "blocked": 0, "cycle_seconds": 0, "cycles": 0})
        index = (row["day"] - weeks[0]).days // 7
        if not 0 <= index < len(weeks):  # a source stamp in the future must not break the whole view
            continue
        into["opened"][index] += int(row["opened"])
        into["closed"][index] += int(row["closed"])
        into["blocked"] += int(row["blocked"])
        into["cycle_seconds"] += int(row["cycle_seconds_sum"])
        into["cycles"] += int(row["cycle_count"])
    return series


def _subject(kind: str, key: str, counted: dict[str, Any], labels: dict[tuple[str, str], str]) -> dict[str, Any]:
    cycles = counted["cycles"]
    return {"key": key, "kind": kind, "label": labels.get((kind, key)) or None, "opened": counted["opened"],
            "closed": counted["closed"], "blocked": counted["blocked"],
            "cycle_days_avg": round(counted["cycle_seconds"] / cycles / 86400, 1) if cycles else None}


def _top(series: dict[tuple[str, str], dict[str, Any]], kinds: tuple[str, ...],
         labels: dict[tuple[str, str], str]) -> list[dict[str, Any]]:
    chosen = sorted(((kind, key) for kind, key in series if kind in kinds),
                    key=lambda subject: (-sum(series[subject]["opened"]), subject[1]))[:MAX_SUBJECTS]
    return [_subject(kind, key, series[(kind, key)], labels) for kind, key in chosen]


async def workspace_trends(db: AsyncSession, workspace_id: str, *, weeks: int = DEFAULT_WEEKS) -> dict[str, Any]:
    weeks = max(1, min(int(weeks), MAX_WEEKS))
    starts = week_starts(weeks)
    series = _weekly(await _daily(db, workspace_id, starts[0], utc_now().date()), starts)
    since = datetime.combine(starts[0], datetime.min.time())
    labels = await subject_labels(db, workspace_id, since)
    team = _top(series, (TEAM,), labels)
    return {"weeks": [start.isoformat() for start in starts], "team": team[0] if team else None,
            "people": _top(series, (PERSON,), labels), "customers": _top(series, (CUSTOMER, REQUESTER), labels)}


def _change(now: int, before: int) -> str | None:
    if now >= RISE_MIN_REQUESTS and now >= RISE_FACTOR * max(before, 1):
        return "rise"
    if before >= RISE_MIN_REQUESTS and now * RISE_FACTOR <= before:
        return "fall"
    return None


async def month_comparison(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    today = utc_now().date()
    split, start = today - timedelta(days=MONTH_DAYS - 1), today - timedelta(days=2 * MONTH_DAYS - 1)
    team = {name: {"now": 0, "before": 0} for name in ("opened", "closed", "blocked")}
    requests: dict[tuple[str, str], dict[str, int]] = {}
    for row in await _daily(db, workspace_id, start, today):
        period = "now" if row["day"] >= split else "before"
        if row["subject_kind"] == TEAM:
            for name in team:
                team[name][period] += int(row[name])
        elif row["subject_kind"] in (CUSTOMER, REQUESTER):
            counted = requests.setdefault((row["subject_kind"], row["subject_key"]), {"now": 0, "before": 0})
            counted[period] += int(row["opened"])
    labels = await subject_labels(db, workspace_id, datetime.combine(start, datetime.min.time()))
    moved = [{"kind": kind, "key": key, "label": labels.get((kind, key)) if kind == CUSTOMER else None, **counted,
              "change": change} for (kind, key), counted in requests.items()
             if (change := _change(counted["now"], counted["before"]))]
    moved.sort(key=lambda row: (-abs(row["now"] - row["before"]), row["key"]))
    return {"days": MONTH_DAYS, "team": team, "customers": moved[:MAX_SUBJECTS]}


__all__ = ["DEFAULT_WEEKS", "MAX_WEEKS", "MONTH_DAYS", "month_comparison", "subject_labels", "week_starts",
           "workspace_trends"]
