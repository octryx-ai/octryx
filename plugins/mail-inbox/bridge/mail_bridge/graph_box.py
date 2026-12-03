"""The mailbox over Microsoft Graph (M365): an app's client-credentials token, the folder's messages by arrival, headers
only. The mark is the arrival time in milliseconds, the UID's stand-in."""

from __future__ import annotations

import json
import logging
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from .config import Config
from .imap_box import MailboxError
from .items import Mail, decoded

SELECT = "internetMessageId,subject,from,receivedDateTime"
PAGE = 50
MAX_PAGES = 20
Fetch = Callable[[str, str, dict[str, str], bytes | None], tuple[int, dict[str, Any]]]
logger = logging.getLogger("mail_bridge.graph")


def fetch(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30, context=ssl.create_default_context()) as answer:
            return answer.status, json.loads(answer.read() or b"{}")
    except urllib.error.HTTPError as refused:
        return refused.code, {}


def _millis(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def _moment(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def _mail(entry: Any) -> Mail | None:
    if not isinstance(entry, dict) or not isinstance(entry.get("receivedDateTime"), str):
        return None
    sender = entry.get("from") if isinstance(entry.get("from"), dict) else {}
    address = sender.get("emailAddress") if isinstance(sender.get("emailAddress"), dict) else {}
    try:
        received = _moment(entry["receivedDateTime"])
    except ValueError:
        return None
    message_id = decoded(entry.get("internetMessageId") or entry.get("id") or "")
    return Mail(message_id=message_id, subject=decoded(entry.get("subject") or ""),
                sender=decoded(address.get("address") or ""), received_at=received) if message_id else None


class GraphBox:
    def __init__(self, config: Config, fetcher: Fetch = fetch, clock: Callable[[], float] = time.time) -> None:
        self._config, self._fetch, self._clock = config, fetcher, clock
        self._token, self._expires = "", 0.0

    def use(self, config: Config) -> None:
        # A rotated client secret takes effect on the next pass: the cached token was issued for the old one.
        if config.graph_client_secret != self._config.graph_client_secret:
            self._token, self._expires = "", 0.0
        self._config = config

    def _bearer(self) -> str:
        if self._token and self._clock() < self._expires - 60:
            return self._token
        config = self._config
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": config.graph_client_id,
                                       "client_secret": config.graph_client_secret,
                                       "scope": "https://graph.microsoft.com/.default"}).encode()
        status, answer = self._fetch("POST", f"{config.graph_login_url}/{config.graph_tenant}/oauth2/v2.0/token",
                                     {"Content-Type": "application/x-www-form-urlencoded"}, body)
        if status != 200 or not answer.get("access_token"):
            raise MailboxError(f"the token endpoint answered {status}")
        self._token, self._expires = str(answer["access_token"]), self._clock() + int(answer.get("expires_in") or 3600)
        return self._token

    def _messages(self, query: dict[str, str], enough: int | None = None) -> list[Mail]:
        config = self._config
        folder = "inbox" if config.folder.upper() == "INBOX" else urllib.parse.quote(config.folder)
        box = urllib.parse.quote(config.mailbox)
        url: Any = (f"{config.graph_url}/users/{box}/mailFolders/{folder}/messages?"
                    + urllib.parse.urlencode({"$select": SELECT, "$top": str(PAGE), **query}))
        found: list[Mail] = []
        for _ in range(MAX_PAGES):
            if not url or (enough is not None and len(found) >= enough):
                break
            # The bearer token goes only to Graph itself, never to a host a next link names.
            if not isinstance(url, str) or not url.startswith(f"{config.graph_url}/"):
                raise MailboxError("Graph's next link leaves the configured Graph address")
            status, answer = self._fetch("GET", url, {"Authorization": f"Bearer {self._bearer()}"}, None)
            if status != 200:
                raise MailboxError(f"Graph answered {status}")
            entries = answer.get("value") if isinstance(answer, dict) else None
            for entry in entries if isinstance(entries, list) else []:
                if (mail := _mail(entry)) is None:
                    logger.warning("mail_bridge.graph_entry_skipped")
                else:
                    found.append(mail)
            url = answer.get("@odata.nextLink") if isinstance(answer, dict) else None
        return found

    def validity(self) -> str:
        # Graph has no UIDVALIDITY: the mark is a time, valid for the mailbox as long as it has this address.
        return f"graph:{self._config.mailbox}"

    def newest_uid(self) -> int:
        newest = self._messages({"$orderby": "receivedDateTime desc", "$top": "1"}, enough=1)[:1]
        return _millis(newest[0].received_at) if newest else 0

    def after(self, mark: int) -> list[tuple[int, Mail]]:
        # Graph keeps arrival to the second: mail at the mark itself is answered too, the watcher knows which it took.
        since = datetime.fromtimestamp(mark / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        mails = self._messages({"$filter": f"receivedDateTime ge {since}", "$orderby": "receivedDateTime asc"})
        return [(_millis(mail.received_at), mail) for mail in mails if _millis(mail.received_at) >= mark]

    def since(self, minutes: int | None, limit: int) -> list[Mail]:
        query = {"$orderby": "receivedDateTime desc", "$top": str(min(limit, PAGE))}
        if minutes:
            cutoff = (datetime.now(UTC) - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
            query["$filter"] = f"receivedDateTime ge {cutoff}"
        return self._messages(query, enough=limit)[:limit]


__all__ = ["GraphBox", "fetch"]
