from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[3] / "plugins" / "mail-inbox" / "bridge"
sys.path.insert(0, str(BRIDGE))

from mail_bridge import config as bridge_config  # noqa: E402

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
ORGS = {"acme.example": "ACME Retail"}
TOKEN = "t" * 43


def bridge_env(tmp_path: Path, **env) -> dict[str, str]:
    secrets = tmp_path / "secrets.json"
    secrets.write_text(json.dumps({"install_id": "install-1", "event_secret": "s3cret", "imap_password": "pw",
                                   "mcp_tokens": [TOKEN]}))
    return {"MAIL_BRIDGE_SECRETS": str(secrets), "MAIL_BRIDGE_MAILBOX": "support@octryx.test",
            "MAIL_BRIDGE_OCTRYX_URL": "https://octryx.test", "MAIL_BRIDGE_IMAP_HOST": "imap.test",
            "MAIL_BRIDGE_IMAP_USER": "support", "MAIL_BRIDGE_STATE": str(tmp_path / "state.json"),
            "MAIL_BRIDGE_ORGANIZATIONS": json.dumps(ORGS), **env}


def bridge_settings(tmp_path: Path, **env) -> bridge_config.Config:
    return bridge_config.load(bridge_env(tmp_path, **env))


class ScriptedImap:
    # An IMAP server's answers to what the bridge asks: one folder, read-only, headers by UID. raw and arrived replace
    # a mail's header block or INTERNALDATE where a test needs a broken or zoned one.
    def __init__(self, mails: dict[int, tuple[str, str, str]]) -> None:
        self.mails, self.calls, self.uid_validity = mails, [], b"7"
        self.raw: dict[int, bytes] = {}
        self.arrived: dict[int, str] = {}

    def login(self, user, password):
        self.calls.append(("login", user))
        return "OK", [b"logged in"]

    def select(self, folder, readonly):
        self.calls.append(("select", folder, readonly))
        return "OK", [str(len(self.mails)).encode()]

    def response(self, code):
        return code, [self.uid_validity]

    def uid(self, command, *args):
        if command == "SEARCH":
            criteria = args[-1]
            low = int(criteria.split()[1].split(":")[0]) if criteria.startswith("UID") else 0
            found = [str(number).encode() for number in sorted(self.mails) if number >= low] or \
                ([str(max(self.mails)).encode()] if self.mails and criteria.startswith("UID") else [])
            return "OK", [b" ".join(found)]
        data = []
        for number in (int(value) for value in args[0].split(",")):
            message_id, subject, sender = self.mails[number]
            header = self.raw.get(number) or \
                f"Message-ID: {message_id}\r\nSubject: {subject}\r\nFrom: {sender}\r\n\r\n".encode()
            arrived = self.arrived.get(number, f"01-Dec-2026 09:{number:02d}:00 +0000")
            meta = (f'{number} (UID {number} INTERNALDATE "{arrived}" '
                    f'BODY[HEADER.FIELDS (MESSAGE-ID SUBJECT FROM DATE)] {{{len(header)}}}')
            data += [(meta.encode(), header), b")"]
        return "OK", data

    def logout(self):
        return "BYE", []
