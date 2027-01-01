"""The one rule for where a sign-in may return to: a path of this site that is not itself a sign-in page."""

from __future__ import annotations

DEFAULT_RETURN_PATH = "/chat"

# Returning to one of these after a sign-in would sign the user out again or show the sign-in once more.
_AUTH_PAGES = frozenset(f"{prefix}/{page}" for prefix in ("/chat", "/admin") for page in ("login", "logout", "setup"))


def safe_return_path(raw: str | None) -> str | None:
    value = str(raw or "").strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return None
    # Browsers drop tabs and newlines inside a URL, which would turn "/<tab>/host" into "//host".
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        return None
    path = value.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    return None if path in _AUTH_PAGES else value


__all__ = ["DEFAULT_RETURN_PATH", "safe_return_path"]
