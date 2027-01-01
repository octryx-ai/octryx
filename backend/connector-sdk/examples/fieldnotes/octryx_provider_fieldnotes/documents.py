"""Knowledge source restricted to an explicit list of notes in one workspace."""

import asyncio
import hashlib

from app.services.knowledge.sources.sync.contract import (
    REASON_CONNECTION_NOT_CONFIGURED,
    REASON_SCOPE_NOT_ALLOWED,
    AclFacet,
    ConnectorError,
    ItemContent,
    ListingPage,
    SourceItem,
)
from app.services.knowledge.sources.sync.provider_contract import ConnectorKind, ScopeFields, scope_keys

from .catalog import TICKET, load
from .evidence import source_url

IDS = "fieldnotes_ids"


def _configure(fields):
    ids = scope_keys(fields.get(IDS), TICKET, upper=False)
    return ScopeFields({IDS: list(ids)})


async def _resolve(db, project_id, scope):
    book = await asyncio.to_thread(load, project_id)
    if not book:
        raise ConnectorError(REASON_CONNECTION_NOT_CONFIGURED)
    return book


def _within(scope, book):
    ids = scope.get(IDS)
    return (set(scope) == {IDS} and isinstance(ids, list) and 0 < len(ids) <= 20
            and all(isinstance(key, str) and key in book.notes for key in ids) and len(ids) == len(set(ids)))


class Documents:
    kind = "fieldnotes"
    requires_parser = False

    def __init__(self, request):
        book, scope = request.connection, request.scope
        if request.row.project_id != book.workspace or not _within(scope, book):
            raise ConnectorError(REASON_SCOPE_NOT_ALLOWED)
        self.book = book
        self.keys = tuple(scope[IDS])

    def _item(self, key):
        note = self.book.notes[key]
        marker = hashlib.sha256((note["title"] + "\x00" + note["description"]).encode()).hexdigest()
        return SourceItem(key, note["title"], source_url((self.book.repository, key)), marker, AclFacet.scope())

    async def list_items(self, token, *, limit):
        start = self.keys.index(token) if token is not None else 0
        end = start + limit
        items = tuple(self._item(key) for key in self.keys[start:end])
        return ListingPage(items, self.keys[end] if end < len(self.keys) else None)

    async def fetch(self, item):
        if item.external_id not in self.keys or self._item(item.external_id) != item:
            raise ConnectorError(REASON_SCOPE_NOT_ALLOWED)
        return ItemContent(self.book.notes[item.external_id]["description"].encode(), "text/plain")

    async def expand_acl(self, acl):
        return None


KIND = ConnectorKind("fieldnotes", Documents, fields={IDS: (list[str] | None, None)},
                     configure=_configure, resolve=_resolve, within=_within)
