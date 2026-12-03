"""The bridge's settings: plain values from the environment, secrets only from a mounted JSON file."""

from __future__ import annotations

import ipaddress
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

PROVIDERS = ("imap", "graph")
GRAPH_URL = "https://graph.microsoft.com/v1.0"
GRAPH_LOGIN_URL = "https://login.microsoftonline.com"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Config:
    provider: str
    mailbox: str
    folder: str
    octryx_url: str
    install_id: str
    event_secret: str
    state_file: Path
    poll_seconds: int = 30
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""
    graph_tenant: str = ""
    graph_client_id: str = ""
    graph_client_secret: str = ""
    graph_url: str = GRAPH_URL
    graph_login_url: str = GRAPH_LOGIN_URL
    link_template: str = ""
    organizations: dict[str, str] = field(default_factory=dict)
    mcp_tokens: tuple[str, ...] = ()


def _secrets(path: str) -> dict[str, object]:
    if not path:
        raise ConfigError("MAIL_BRIDGE_SECRETS names the mounted secret file")
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        raise ConfigError(f"the secret file cannot be read ({type(error).__name__})") from None
    if not isinstance(data, dict):
        raise ConfigError("the secret file is a JSON object")
    return {str(key): value for key, value in data.items()}


def mcp_tokens(secrets: dict[str, object]) -> tuple[str, ...]:
    # Each Workspace activation's MCP token the admin put here on purpose; a list lets a rotation overlap.
    listed = secrets.get("mcp_tokens")
    tokens = [*(listed if isinstance(listed, list) else []), secrets.get("mcp_token")]
    return tuple(str(token) for token in tokens if isinstance(token, str) and len(token) >= 32)


def _loopback(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def load_secrets(path: str) -> dict[str, object]:
    return _secrets(path)


def load(env: dict[str, str] | None = None) -> Config:
    env = dict(os.environ if env is None else env)
    raw = _secrets(env.get("MAIL_BRIDGE_SECRETS", ""))
    secrets = {key: str(value) for key, value in raw.items() if isinstance(value, str | int)}
    provider = env.get("MAIL_BRIDGE_PROVIDER", "imap").strip().lower()
    if provider not in PROVIDERS:
        raise ConfigError(f"MAIL_BRIDGE_PROVIDER is one of: {', '.join(PROVIDERS)}")
    organizations = json.loads(env.get("MAIL_BRIDGE_ORGANIZATIONS") or "{}")
    config = Config(
        provider=provider, mailbox=env.get("MAIL_BRIDGE_MAILBOX", "").strip(),
        folder=env.get("MAIL_BRIDGE_FOLDER", "INBOX").strip() or "INBOX",
        octryx_url=env.get("MAIL_BRIDGE_OCTRYX_URL", "").rstrip("/"), install_id=secrets.get("install_id", ""),
        event_secret=secrets.get("event_secret", ""),
        state_file=Path(env.get("MAIL_BRIDGE_STATE", "/var/lib/mail-bridge/state.json")),
        poll_seconds=max(5, int(env.get("MAIL_BRIDGE_POLL_SECONDS") or 30)),
        imap_host=env.get("MAIL_BRIDGE_IMAP_HOST", ""), imap_port=int(env.get("MAIL_BRIDGE_IMAP_PORT") or 993),
        imap_user=env.get("MAIL_BRIDGE_IMAP_USER", ""), imap_password=secrets.get("imap_password", ""),
        graph_tenant=env.get("MAIL_BRIDGE_GRAPH_TENANT", ""),
        graph_client_id=env.get("MAIL_BRIDGE_GRAPH_CLIENT_ID", ""),
        graph_client_secret=secrets.get("graph_client_secret", ""),
        graph_url=env.get("MAIL_BRIDGE_GRAPH_URL", GRAPH_URL).rstrip("/"),
        graph_login_url=env.get("MAIL_BRIDGE_GRAPH_LOGIN_URL", GRAPH_LOGIN_URL).rstrip("/"),
        link_template=env.get("MAIL_BRIDGE_LINK_TEMPLATE", ""),
        organizations={str(domain).lower(): str(org) for domain, org in dict(organizations).items()},
        mcp_tokens=mcp_tokens(raw),
    )
    # The event secret signs every push: in clear it only travels to this host itself, or where a test setup says so.
    if (config.octryx_url and not config.octryx_url.startswith("https://") and not _loopback(config.octryx_url)
            and env.get("MAIL_BRIDGE_ALLOW_PLAIN_HTTP") != "1"):
        raise ConfigError("MAIL_BRIDGE_OCTRYX_URL must be https (plain http only to this host)")
    # The install id and event secret may come later (the plugin is switched on after the bridge starts): the source
    # answers without them, and the watcher waits for them (watcher.pushes).
    missing = [name for name, value in (
        ("MAIL_BRIDGE_MAILBOX", config.mailbox), ("MAIL_BRIDGE_OCTRYX_URL", config.octryx_url),
        *((("MAIL_BRIDGE_IMAP_HOST", config.imap_host), ("MAIL_BRIDGE_IMAP_USER", config.imap_user),
           ("imap_password", config.imap_password)) if provider == "imap" else
          (("MAIL_BRIDGE_GRAPH_TENANT", config.graph_tenant), ("MAIL_BRIDGE_GRAPH_CLIENT_ID", config.graph_client_id),
           ("graph_client_secret", config.graph_client_secret)))) if not value]
    if missing:
        raise ConfigError(f"missing: {', '.join(missing)}")
    return config


__all__ = ["PROVIDERS", "Config", "ConfigError", "load", "load_secrets", "mcp_tokens"]
