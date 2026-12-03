"""Watching the mailbox: the first pass only notes where it stands (mail already there starts no flow), every later
pass pushes each new mail once, oldest first, and moves the mark only past what Octryx took."""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from typing import Protocol

from .config import Config
from .items import Mail, item, mail_id
from .push import PushRefusedError, event, push

logger = logging.getLogger("mail_bridge.watcher")


class Box(Protocol):
    def after(self, mark: int) -> list[tuple[int, Mail]]: ...

    def newest_uid(self) -> int: ...

    def validity(self) -> str: ...

    def use(self, config: Config) -> None: ...


def _state(config: Config, validity: str) -> tuple[int, list[str]] | None:
    # A mark counts only for the mailbox it was taken in: a recreated mailbox (new UIDVALIDITY) numbers its mail anew.
    try:
        kept = json.loads(config.state_file.read_text())
        if str(kept.get("validity")) != validity:
            return None
        return int(kept["mark"]), [str(taken) for taken in kept.get("at_mark") or []]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _keep(config: Config, mark: int, validity: str, at_mark: list[str]) -> None:
    # at_mark: the mail already taken at the mark itself (Graph's mark is a second, which several mails can share).
    config.state_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = config.state_file.with_suffix(".tmp")
    temporary.write_text(json.dumps({"mark": mark, "validity": validity, "at_mark": at_mark}))
    temporary.replace(config.state_file)


def baseline(config: Config, box: Box) -> bool:
    # The first look notes how far the mailbox goes, before any secret: mail already there never starts a flow.
    validity = box.validity()
    if _state(config, validity) is not None:
        return False
    if config.state_file.exists():
        logger.warning("mail_bridge.mailbox_renumbered: starting again from what is there now")
    mark = box.newest_uid()
    _keep(config, mark, validity, [mail_id(mail.message_id) for uid, mail in box.after(mark) if uid == mark])
    return True


def watch_once(config: Config, box: Box, *, send: Callable = push) -> int:
    if baseline(config, box):
        return 0
    validity = box.validity()
    mark, at_mark = _state(config, validity) or (0, [])
    pushed = 0
    for uid, mail in box.after(mark):
        identifier = mail_id(mail.message_id)
        if uid < mark or (uid == mark and identifier in at_mark):
            continue
        found = item(mail, mailbox=config.mailbox, organizations=config.organizations,
                     link_template=config.link_template)
        try:
            send(config, event(found, mailbox=config.mailbox, sender=mail.sender))
            pushed += 1
        except PushRefusedError as refused:
            if not refused.permanent:
                logger.warning("mail_bridge.push_refused status=%s uid=%s: tried again next pass", refused.status, uid)
                break
            logger.error("mail_bridge.push_rejected status=%s uid=%s: Octryx refuses this mail, skipped",
                         refused.status, uid)
        mark, at_mark = (mark, [*at_mark, identifier]) if uid == mark else (uid, [identifier])
        _keep(config, mark, validity, at_mark)
    return pushed


def run_forever(load: Callable[[], Config], box: Box, stop: threading.Event) -> None:
    # The settings are read again every pass: an event secret issued or a password rotated later is used without a
    # restart.
    while not stop.is_set():
        config = None
        try:
            config = load()
            box.use(config)
            if config.install_id and config.event_secret:
                watch_once(config, box)
            elif not baseline(config, box):
                logger.info("mail_bridge.waiting_for_event_secret")
        except Exception:  # a failed pass (mail server, network, settings) is logged; the next pass tries again
            logger.exception("mail_bridge.watch_failed")
        stop.wait(config.poll_seconds if config is not None else 30)


__all__ = ["Box", "baseline", "run_forever", "watch_once"]
