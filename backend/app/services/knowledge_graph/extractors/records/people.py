"""Person nodes from source records, linked across connectors by their account identifiers."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...identity import attribute_source
from ...store import upsert_node
from .person_identity import PersonIdentifiers, match_person, record_accounts

# source_people role -> edge type for authorship-ish contributions.
_CONTRIBUTION_EDGE_BY_ROLE = {
    "creator": "authored",
    "author": "authored",
    "updated_by": "contributed_to",
    "editor": "contributed_to",
    "comment_author": "contributed_to",
    "publisher": "contributed_to",
}


async def ingest_person_identity(
    db: AsyncSession,
    *,
    project_id: str | None,
    display_name: str,
    usernames: list[str] | None = None,
    emails: list[str] | None = None,
    source_ref: str | None = None,
    other_names: list[str] | None = None,
    description: str = "",
) -> Any:
    """Upsert a Person node. Email and username decide the identity; a name shared by several people does not."""
    aliases = [*(usernames or []), *(emails or []), *(other_names or [])]
    display = str(display_name or "").strip() or str((usernames or emails or ["unknown"])[0])
    person = PersonIdentifiers.of(display, usernames or [], emails or [], other_names or [])
    match = await match_person(db, project_id=project_id, person=person, source_ref=source_ref)
    node = await upsert_node(
        db,
        project_id=project_id,
        node_type="person",
        node_key=match.node_key,
        display_name=display,
        description=description or f"Person {display}",
        aliases=aliases,
        source_refs=[source_ref] if source_ref else None,
        resolve_by_alias=False,
    )
    await record_accounts(db, node, person)
    await attribute_source(
        db, node, matched_alias=match.matched_alias, source_ref=source_ref, introduced=match.introduced
    )
    # A link can leave a username as the surviving display name ("alice");
    # when a source provides the human-readable full name, upgrade to it.
    if " " in display and " " not in str(node.display_name or ""):
        node.display_name = display
    return node


async def ingest_person_from_source(
    db: AsyncSession,
    *,
    project_id: str | None,
    person: dict[str, Any],
    source_ref: str | None = None,
) -> Any | None:
    """Upsert a person node from a normalized ``source_people`` entry, feeding every identifier into the alias table."""
    display = str(person.get("display_name") or person.get("name") or "").strip()
    username = str(person.get("username") or "").strip()
    email = str(person.get("email") or "").strip()
    name = str(person.get("name") or "").strip()
    if not (display or username or name):
        return None

    # ``name`` is the connector's account name when a display name stands beside it; free text is only a name.
    is_account = bool(name) and name != display and not any(char.isspace() for char in name)
    return await ingest_person_identity(
        db,
        project_id=project_id,
        display_name=display or username or name,
        usernames=sorted({value for value in (username, name if is_account else "") if value}),
        emails=[email] if email else [],
        source_ref=source_ref,
        other_names=[name] if name and name != display and not is_account else [],
    )
