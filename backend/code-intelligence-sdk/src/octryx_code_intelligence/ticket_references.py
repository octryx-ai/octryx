"""Issue references in commit messages, each kept as specific as it was written.

A qualified reference (``owner/repo#5`` or an issue URL) is returned whole or not at all. It is never shortened to
``#5`` or to a key, because that could name an issue of another repository or tracker. URLs lose their query and
fragment, and a URL with user information is dropped. Every returned reference reads back as itself.
"""

from __future__ import annotations

import re

from .service_records import record_link

__all__ = ["MAX_REFERENCES", "TOKEN_SHAPE", "issue_references"]

MAX_REFERENCES = 20
MAX_REFERENCE_CHARS = 300

# Text shaped like an access token. Use it with IGNORECASE.
TOKEN_SHAPE = (
    r"\b(?:gh[a-z]_|github_pat_|glpat-|xox[a-z]-|sk-|AKIA|ASIA|eyJ)[a-z0-9_-]{8,}"
    r"|(?<![a-z0-9+=_])(?=[a-z+=_]*[0-9])[a-z0-9+=_]{24,}"
)
_TOKEN = re.compile(TOKEN_SHAPE, re.IGNORECASE)

_NUMBER = r"[1-9][0-9]{0,8}"
_KEY = rf"[A-Z][A-Z0-9]{{1,9}}-{_NUMBER}"
# URLs and qualified references are matched first and as a whole, so that no part of them is read as a reference.
_REFERENCE = re.compile(
    r"(?P<url>[A-Za-z][A-Za-z0-9+.-]{0,20}://(?:[^\s/]*@)?[^\s<>\"'`()\[\]{}|,;\\]*)"
    r"|(?<![\w.@/%~+=&-])(?=[\w.@%~+=&-]*/)(?P<path>[\w.@/%~+=&-]+)(?<!/)#(?P<number>[0-9][\w-]*)"
    rf"|(?<![\w&#/-])(?:AB)?#{_NUMBER}(?![\w-])"
    r"|(?<![A-Za-z0-9_-])(?:INC|CHG|RITM|SCTASK|TASK|PRB)[0-9]{4,12}(?![A-Za-z0-9])"
    rf"|(?<![A-Za-z0-9_-])(?P<project>[A-Z][A-Z0-9]{{1,9}})-{_NUMBER}(?![A-Za-z0-9])"
)
# Standards and algorithms that are written like issue keys.
_NOT_PROJECTS = frozenset({"AES", "CVE", "CWE", "ISO", "MD", "RFC", "SHA", "UTF"})

_NOT_DOTS = r"(?!(?:\.{1,2}|-)(?:[/#]|$))"
_SEGMENT = rf"{_NOT_DOTS}[A-Za-z0-9_.-]+"
_QUALIFIED = re.compile(rf"{_SEGMENT}(?:/{_SEGMENT})+#{_NUMBER}")
_ISSUE_URL = re.compile(
    r"(?P<scheme>https?)://(?P<host>[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[0-9]{1,5})?)"
    r"(?:(?P<path>"
    rf"(?:/{_SEGMENT}){{2}}/issues/{_NUMBER}"  # GitHub and Bitbucket, which may add a title
    r")(?:/[^/@]*)?|(?P<other>"
    rf"(?:/{_SEGMENT}){{2,}}/-/issues/{_NUMBER}"  # GitLab
    rf"|(?:/{_NOT_DOTS}(?:[A-Za-z0-9_.-]|%20)+)+/_workitems/edit/{_NUMBER}"  # Azure DevOps
    rf"|(?:/{_SEGMENT}){{0,2}}/browse/{_KEY}"  # Jira, possibly below a context path
    r"))"
)
_SCHEME_AND_HOST = re.compile(r"[^:/]+://[^/]*")


def issue_references(message: str) -> list[str]:
    """Return the distinct issue references of a commit message, up to ``MAX_REFERENCES``."""
    found: dict[str, None] = {}
    for match in _REFERENCE.finditer(message):
        if reference := _canonical(match):
            found[reference] = None
            if len(found) == MAX_REFERENCES:
                break
    return list(found)


def _canonical(match: re.Match[str]) -> str | None:
    if match["url"]:
        return _issue_url(match["url"])
    if match["path"]:
        return match[0] if _QUALIFIED.fullmatch(match[0]) and _is_safe(match[0]) else None
    return None if match["project"] in _NOT_PROJECTS else match[0]


def _issue_url(url: str) -> str | None:
    if record := record_link(url.rstrip(".,:!")):
        return record
    base = re.split(r"[?#]", url, maxsplit=1)[0].rstrip("./:!*_~")
    if len(base) > MAX_REFERENCE_CHARS:
        return None
    # Only the scheme and the host ignore case.
    base = _SCHEME_AND_HOST.sub(lambda match: match[0].lower(), base, count=1)
    match = _ISSUE_URL.fullmatch(base)
    if not match:
        return None
    reference = f"{match['scheme']}://{match['host']}{match['path'] or match['other']}"
    return reference if _is_safe(reference) else None


def _is_safe(reference: str) -> bool:
    return len(reference) <= MAX_REFERENCE_CHARS and not _TOKEN.search(reference)
