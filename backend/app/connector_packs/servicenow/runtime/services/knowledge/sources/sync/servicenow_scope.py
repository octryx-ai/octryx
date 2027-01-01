"""The configured ServiceNow scope, and the queries a sync reads it with."""

from __future__ import annotations

import re

from ....servicenow_record_query import EncodedQueryError, validate_encoded_query
from ...ledger.errors import InvalidEvidenceRequestError

KNOWLEDGE_TABLE = "kb_knowledge"
RECORD_TABLES = frozenset({"incident", "problem", "change_request"})
MAX_KNOWLEDGE_BASES = 20
ORDER_CLAUSE = "ORDERBYsys_created_on^ORDERBYsys_id"

_SYS_ID = re.compile(r"^[0-9a-f]{32}$")


def _narrowing(raw: object) -> str | None:
    try:
        return validate_encoded_query(raw)
    except EncodedQueryError:
        raise InvalidEvidenceRequestError() from None


def _knowledge_bases(raw: object) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list | tuple) or len(raw) > MAX_KNOWLEDGE_BASES:
        raise InvalidEvidenceRequestError()
    ids = []
    for item in raw:
        if type(item) is not str or not _SYS_ID.fullmatch(item.strip().lower()):
            raise InvalidEvidenceRequestError()
        ids.append(item.strip().lower())
    return list(dict.fromkeys(ids))


def _tables(raw: object) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list | tuple) or len(raw) > len(RECORD_TABLES):
        raise InvalidEvidenceRequestError()
    tables = []
    for item in raw:
        if type(item) is not str or item.strip().lower() not in RECORD_TABLES:
            raise InvalidEvidenceRequestError()
        tables.append(item.strip().lower())
    return sorted(set(tables))


def validate_servicenow_scope(
    *, knowledge_bases: object, tables: object, article_query: object, record_query: object
) -> dict[str, object]:
    bases, record_tables = _knowledge_bases(knowledge_bases), _tables(tables)
    if not bases and not record_tables:
        raise InvalidEvidenceRequestError()
    articles, records = _narrowing(article_query), _narrowing(record_query)
    if (articles and not bases) or (records and not record_tables):
        raise InvalidEvidenceRequestError()
    return {"knowledge_bases": bases, "tables": record_tables, "article_query": articles, "record_query": records}


def scope_tables(scope: dict) -> tuple[str, ...]:
    tables = [KNOWLEDGE_TABLE] if scope.get("knowledge_bases") else []
    return (*tables, *(str(table) for table in scope.get("tables") or ()))


def _query(scope_clause: str, author_filter: str | None) -> str:
    parts = [scope_clause, author_filter, ORDER_CLAUSE] if author_filter else [scope_clause, ORDER_CLAUSE]
    return "^".join(parts)


def article_query(knowledge_bases: tuple[str, ...], author_filter: str | None) -> str:
    bases = ",".join(knowledge_bases)
    return _query(f"kb_knowledge_baseIN{bases}^workflow_state=published^active=true", author_filter)


def record_query(author_filter: str | None) -> str:
    # The table itself is the scope of a record target; the filter can only narrow it.
    return _query("sys_idISNOTEMPTY", author_filter)


__all__ = [
    "KNOWLEDGE_TABLE",
    "RECORD_TABLES",
    "article_query",
    "record_query",
    "scope_tables",
    "validate_servicenow_scope",
]
