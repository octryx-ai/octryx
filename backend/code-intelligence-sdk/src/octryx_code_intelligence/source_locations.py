"""Strict reading of web addresses and git remotes. Nothing here opens a connection.

An address that is not plainly safe gives None: only https, no sign-in, query, fragment, dot segment or
unusual character. A git remote may also use ssh, and its sign-in is dropped because it does not identify it.
"""

from __future__ import annotations

import re
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

__all__ = ["SEGMENT", "Location", "Repository", "instance_location", "normal_path", "remote_location", "web_location"]

MAX_URL_CHARS = 500

# One path segment, never "." or "..". A space is the only escape that a project name needs.
SEGMENT = r"(?!\.\.?(?:[/#]|\Z))(?:[A-Za-z0-9._~-]|%20)+"
_PATH = re.compile(rf"(?:/{SEGMENT})*")
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"(?=.{{1,253}}\Z){_LABEL}(?:\.{_LABEL})+")
_SCP_REMOTE = re.compile(r"(?:[A-Za-z0-9._-]+@)?(?P<host>[A-Za-z0-9.-]+):(?P<path>[^/:].*)")


class Location(NamedTuple):
    authority: str  # lower-case host, with the port unless it is the default one
    path: str  # empty, or segments that each follow a slash


class Repository(NamedTuple):
    """The repository that a reference was found in. ``location`` is None when its remote is unusable."""

    provider: str
    location: Location | None


def web_location(url: object) -> Location | None:
    if not isinstance(url, str) or len(url) > MAX_URL_CHARS or not url.isascii():
        return None
    if any(char <= " " or char in "\\?#\x7f" for char in url):
        return None
    try:
        parts = urlsplit(url)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or "@" in parts.netloc or parts.netloc.endswith(":"):
        return None
    if not _HOST.fullmatch(host) or not _PATH.fullmatch(parts.path):
        return None
    return Location(host if port in (None, 443) else f"{host}:{port}", parts.path)


def remote_location(url: object) -> Location | None:
    """Return the web location of a git remote. An ssh port says nothing about the web port and is dropped."""
    text = url.strip() if isinstance(url, str) else ""
    if not text.isprintable():  # urlsplit would silently drop a line break
        return None
    if "://" not in text:
        match = _SCP_REMOTE.fullmatch(text)
        address = f"https://{match['host']}/{match['path']}" if match else ""
    else:
        try:
            parts = urlsplit(text)
            host = parts.hostname or ""
        except ValueError:
            return None
        if parts.query or parts.fragment or parts.scheme not in ("https", "ssh"):
            return None
        authority = host if parts.scheme == "ssh" else parts.netloc.rpartition("@")[2]
        address = f"https://{authority}{parts.path}"
    location = web_location(address.removesuffix("/").removesuffix(".git"))
    return location if location and location.path else None


def instance_location(instance: str) -> Location | None:
    """Return the location that a source instance names, or None for a plain connection name."""
    address = instance.removesuffix("/")
    return web_location(address if "://" in address else f"https://{address}")


def normal_path(path: str) -> str:
    """Return the form used to compare project paths, which every supported host treats without case."""
    return unquote(path).strip("/").casefold()
