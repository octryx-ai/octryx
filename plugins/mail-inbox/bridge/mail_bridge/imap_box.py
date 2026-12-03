"""The mailbox over IMAP: read-only, headers only (Message-ID, Subject, From and the server's arrival time)."""

from __future__ import annotations

import email
import imaplib
import logging
import re
import ssl
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

from .config import Config
from .items import Mail, decoded

logger = logging.getLogger("mail_bridge.imap")

HEADERS = "BODY.PEEK[HEADER.FIELDS (MESSAGE-ID SUBJECT FROM DATE)]"
_UID = re.compile(rb"UID (\d+)")
_ARRIVED = re.compile(rb'INTERNALDATE "([^"]+)"')


class MailboxError(RuntimeError):
    pass


Connect = Callable[[Config], imaplib.IMAP4]


def connect(config: Config) -> imaplib.IMAP4:
    return imaplib.IMAP4_SSL(config.imap_host, config.imap_port, ssl_context=ssl.create_default_context(), timeout=30)


def _ok(answer: tuple[str, list]) -> list:
    status, data = answer
    if status != "OK":
        raise MailboxError(f"the mail server answered {status}")
    return data


def _arrived(meta: bytes, header: email.message.Message) -> datetime:
    # Internaldate2tuple answers in the host's local time; the zone written in INTERNALDATE is the truth.
    if found := _ARRIVED.search(meta):
        try:
            return datetime.strptime(found.group(1).decode().strip(), "%d-%b-%Y %H:%M:%S %z").astimezone(UTC)
        except ValueError:
            pass
    try:
        return parsedate_to_datetime(header.get("Date", "")).astimezone(UTC)
    except (TypeError, ValueError):
        return datetime.now(UTC)


class ImapBox:
    def __init__(self, config: Config, opener: Connect = connect) -> None:
        self._config, self._open = config, opener

    def use(self, config: Config) -> None:
        # The watcher hands every pass's settings over: a rotated mailbox password is used without a restart.
        self._config = config

    def _session(self) -> imaplib.IMAP4:
        box = self._open(self._config)
        _ok(box.login(self._config.imap_user, self._config.imap_password))
        _ok(box.select(f'"{self._config.folder}"', readonly=True))
        return box

    def _fetch(self, box: imaplib.IMAP4, uids: list[bytes]) -> list[tuple[int, Mail]]:
        found: list[tuple[int, Mail]] = []
        if not uids:
            return found
        data = _ok(box.uid("FETCH", b",".join(uids).decode(), f"(UID INTERNALDATE {HEADERS})"))
        # imaplib answers (name, values) here, not (status, data): the folder's UIDVALIDITY, if the server sent one.
        values = box.response("UIDVALIDITY")[1] or [b"0"]
        validity = (values[0] or b"0").decode() if isinstance(values[0], bytes) else str(values[0] or "0")
        for part in data:
            if not isinstance(part, tuple) or not (uid := _UID.search(part[0])):
                continue
            number = int(uid.group(1))
            fallback = f"<uid-{validity}-{number}@{self._config.mailbox}>"
            try:
                header = email.message_from_bytes(part[1])
                mail = Mail(message_id=decoded(header.get("Message-ID")) or fallback,
                            subject=decoded(header.get("Subject")), sender=decoded(header.get("From")),
                            received_at=_arrived(part[0], header))
            except Exception:  # noqa: BLE001 - one unreadable mail is an item without its headers, never a stop
                logger.warning("mail_bridge.unreadable_header uid=%s", number)
                mail = Mail(message_id=fallback, subject="(unreadable header)", sender="", received_at=datetime.now(UTC))
            found.append((number, mail))
        return sorted(found, key=lambda entry: entry[0])

    def after(self, uid: int) -> list[tuple[int, Mail]]:
        # Mail that arrived after the given UID, oldest first ("n:*" always answers the newest; it is dropped).
        box = self._session()
        try:
            uids = [value for value in _ok(box.uid("SEARCH", None, f"UID {uid + 1}:*"))[0].split()
                    if int(value) > uid]
            return self._fetch(box, uids)
        finally:
            box.logout()

    def validity(self) -> str:
        box = self._session()
        try:
            values = box.response("UIDVALIDITY")[1] or [b""]
            return (values[0] or b"").decode() if isinstance(values[0], bytes) else str(values[0] or "")
        finally:
            box.logout()

    def newest_uid(self) -> int:
        box = self._session()
        try:
            uids = _ok(box.uid("SEARCH", None, "ALL"))[0].split()
            return max((int(value) for value in uids), default=0)
        finally:
            box.logout()

    def since(self, minutes: int | None, limit: int) -> list[Mail]:
        box = self._session()
        try:
            day = (datetime.now(UTC) - timedelta(minutes=minutes or 0)).strftime("%d-%b-%Y")
            uids = _ok(box.uid("SEARCH", None, f"SINCE {day}" if minutes else "ALL"))[0].split()
            mails = [mail for _uid, mail in self._fetch(box, uids[-limit:])]
        finally:
            box.logout()
        cutoff = datetime.now(UTC) - timedelta(minutes=minutes) if minutes else None
        return [mail for mail in mails if cutoff is None or mail.received_at >= cutoff][::-1]


__all__ = ["ImapBox", "MailboxError", "connect"]
