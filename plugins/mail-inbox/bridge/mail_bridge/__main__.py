"""python -m mail_bridge: the MCP endpoint over TLS and the mailbox watcher beside it."""

from __future__ import annotations

import logging
import os
import threading

import uvicorn

from .config import load
from .imap_box import ImapBox
from .auth import TokenGate
from .server import build
from .watcher import run_forever


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    config = load()
    if config.provider == "graph":
        from .graph_box import GraphBox

        box = GraphBox(config)
    else:
        box = ImapBox(config)
    hosts = [host.strip() for host in os.environ.get("MAIL_BRIDGE_HOSTS", "mail-bridge.internal:8443").split(",")]
    stop = threading.Event()
    threading.Thread(target=run_forever, args=(load, box, stop), name="mail-watcher", daemon=True).start()
    try:
        app = TokenGate(build(config, box, hosts=hosts).streamable_http_app(), os.environ["MAIL_BRIDGE_SECRETS"])
        uvicorn.run(app, host="0.0.0.0",  # noqa: S104 - in its pod
                    port=int(os.environ.get("MAIL_BRIDGE_PORT") or 8443),
                    ssl_certfile=os.environ["MAIL_BRIDGE_TLS_CERT"], ssl_keyfile=os.environ["MAIL_BRIDGE_TLS_KEY"])
    finally:
        stop.set()


if __name__ == "__main__":
    main()
