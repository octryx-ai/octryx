"""A received mail as the source contract's item: the subject, the sender's organization and when it arrived. No
person's name or address ever leaves the bridge, and no body."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.header import decode_header, make_header
from email.utils import parseaddr
from urllib.parse import quote

MAX_SUBJECT = 300


@dataclass(frozen=True, slots=True)
class Mail:
    message_id: str
    subject: str
    sender: str
    received_at: datetime


def mail_id(message_id: str) -> str:
    return "mail-" + hashlib.sha256(message_id.strip().encode()).hexdigest()[:24]


def _clean(text: str) -> str:
    # A raw 8-bit header comes back with surrogate escapes; what leaves the bridge is always valid UTF-8.
    return text.encode("utf-8", "replace").decode("utf-8").strip()


def decoded(value: object) -> str:
    # Any sender can write any header: a broken encoded-word or an 8-bit Header object never stops a read.
    try:
        return _clean(str(make_header(decode_header(value or ""))))
    except Exception:  # noqa: BLE001 - HeaderParseError is not a ValueError; the raw text is the fallback
        return _clean(str(value or ""))


def sender_domain(sender: str) -> str:
    address = parseaddr(sender)[1]
    return address.rpartition("@")[2].strip().lower() if "@" in address else ""


def organization(domain: str, organizations: dict[str, str]) -> str | None:
    # The org a domain belongs to (a configured name, else the domain itself): a customer, never a person.
    if not domain:
        return None
    parts = domain.split(".")
    for at in range(len(parts) - 1):
        if (named := organizations.get(".".join(parts[at:]))) is not None:
            return named
    return domain


def item(mail: Mail, *, mailbox: str, organizations: dict[str, str], link_template: str = "") -> dict:
    stamp = mail.received_at.astimezone(UTC).isoformat()
    identifier = mail_id(mail.message_id)
    link = link_template.format(id=quote(identifier, safe=""), mailbox=quote(mailbox)) if link_template else None
    return {"id": identifier, "title": (mail.subject or "(no subject)")[:MAX_SUBJECT], "kind": "mail",
            "status": "received", "assignee": None, "customer": organization(sender_domain(mail.sender), organizations),
            "created_at": stamp, "updated_at": stamp, "link": link, "external": True}


__all__ = ["MAX_SUBJECT", "Mail", "decoded", "item", "mail_id", "organization", "sender_domain"]
