"""One increment of a day's fact row in the producer's transaction: a fact is written when its event happens, never
computed from other tables afterwards. Rows hold keys, never names."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import date
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ...models.runtime.team_facts import OutcomeFactDaily, TeamFactDaily, TeamFactSalt
from ...time_utils import utc_now
from .. import service_extensions

KEY_COLUMNS = {TeamFactDaily: ("project_id", "day", "subject_kind", "subject_key", "item_kind"),
               OutcomeFactDaily: ("project_id", "day", "epic_key", "repository")}
PSEUDONYM_PREFIX = "p:"
# Random per Workspace (``team_facts_salts``): rotating an auth secret never re-keys the pseudonyms.
SALT_HEX_CHARS = 64
# Sources that share one account directory: a service desk's agents are the same site's people.
SAME_ACCOUNTS = {
    alias: key for key, policy in service_extensions("tools.policy", "policy").items()
    for alias in getattr(policy, "ACCOUNT_ALIASES", ())
}


async def add_facts(db: AsyncSession, model: type, *, workspace_id: str, day: date, key: dict[str, str],
                    **increments: Any) -> None:
    columns = KEY_COLUMNS[model]
    values = {"project_id": workspace_id, "day": day, **key}
    if set(values) != set(columns) or not increments or set(increments) & set(columns):
        raise ValueError(f"{model.__tablename__}: the key is {', '.join(columns)}; increments are counters")
    project = await db.get(Project, workspace_id)
    if project is None or project.is_active is False:
        return  # a deleted Workspace's facts are erased and stay so
    for name, value in key.items():
        if len(str(value)) > model.__table__.c[name].type.length:
            values[name] = await pseudonym(db, workspace_id, str(value))
    insert = postgresql_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    statement = insert(model).values(id=str(uuid.uuid4()), updated_at=utc_now(), **values, **increments)
    await db.execute(statement.on_conflict_do_update(
        index_elements=list(columns),
        set_={**{name: getattr(model, name) + getattr(statement.excluded, name) for name in increments},
              "updated_at": statement.excluded.updated_at}))


async def _salt(db: AsyncSession, workspace_id: str) -> bytes:
    # Created once: a concurrent first write keeps the row that won, never a second salt.
    insert = postgresql_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    await db.execute(insert(TeamFactSalt).values(project_id=workspace_id, salt=secrets.token_hex(SALT_HEX_CHARS // 2),
                                                 created_at=utc_now())
                     .on_conflict_do_nothing(index_elements=["project_id"]))
    salt = (await db.execute(select(TeamFactSalt.salt).where(TeamFactSalt.project_id == workspace_id))).scalar_one()
    return bytes.fromhex(salt)


def digest(secret: bytes, value: str) -> str:
    return PSEUDONYM_PREFIX + hmac.new(secret, value.strip().lower().encode(), hashlib.sha256).hexdigest()[:24]


async def pseudonym(db: AsyncSession, workspace_id: str, value: str) -> str:
    return digest(await _salt(db, workspace_id), value)


def person_key_of(secret: bytes, source: str, *, stable_id: str | None = None, display: str | None = None) -> str:
    # Only an id the adapter declares stable (account or record ID) is kept as it is.
    source = SAME_ACCOUNTS.get(source, source)
    stable_id, display = str(stable_id or "").strip(), str(display or "").strip()
    if stable_id:
        return f"{source}:{stable_id}"
    return digest(secret, f"{source}:{display}") if display else ""


def customer_key_of(secret: bytes, source: str, *, organisation_id: str | None = None,
                    organisation_name: str | None = None, requester: str | None = None) -> str:
    organisation_id = str(organisation_id or "").strip()
    if organisation_id:
        return f"{source}:org:{organisation_id}"
    for kind, value in (("org", organisation_name), ("requester", requester)):
        if str(value or "").strip():
            return digest(secret, f"{source}:{kind}:{value}")
    return ""


async def person_key(db: AsyncSession, workspace_id: str, source: str, **identity: str | None) -> str:
    return person_key_of(await _salt(db, workspace_id), source, **identity)


async def customer_key(db: AsyncSession, workspace_id: str, source: str, **identity: str | None) -> str:
    return customer_key_of(await _salt(db, workspace_id), source, **identity)


async def erase_workspace_facts(db: AsyncSession, workspace_id: str) -> None:
    for model in (TeamFactDaily, OutcomeFactDaily, TeamFactSalt):
        await db.execute(delete(model).where(model.project_id == workspace_id))


__all__ = ["KEY_COLUMNS", "PSEUDONYM_PREFIX", "SAME_ACCOUNTS", "add_facts", "customer_key", "customer_key_of", "digest",
           "erase_workspace_facts", "person_key", "person_key_of", "pseudonym"]
