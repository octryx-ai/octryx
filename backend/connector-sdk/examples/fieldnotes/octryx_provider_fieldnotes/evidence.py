"""Bind ticket evidence to the selected repository and the caller's Work scope."""

import asyncio

from .catalog import REPOSITORY, TICKET, load


def locate(ticket, remote, selected):
    if TICKET.fullmatch(ticket) and REPOSITORY.fullmatch(remote.url) and remote in selected:
        return remote.url, ticket
    return None


async def read(db, user, workspace, targets):
    from app.services.work_item_scope import work_scope_project_ids

    allowed = await work_scope_project_ids(db, user)
    if allowed is not None and workspace not in allowed:
        return {}
    book = await asyncio.to_thread(load, workspace)
    if not book:
        return {}
    return {target: book.notes[target[1]] for target in targets
            if target[0] == book.repository and target[1] in book.notes}


def source_url(target):
    repository, ticket = target
    return f"{repository}/notes/{ticket}"
