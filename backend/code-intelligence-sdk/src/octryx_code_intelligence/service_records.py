"""Identity-bearing ServiceNow links. Accept only the record id, never arbitrary URL parameters."""

import re
from urllib.parse import unquote, urlsplit

from .source_locations import web_location

_RECORD = re.compile(r"/?(incident|change_request|sc_req_item|sc_task|task|problem)\.do\?sys_id=([a-f0-9]{32})", re.I)
_PREFIX = {"incident": "INC", "change_request": "CHG", "sc_req_item": "RITM", "sc_task": "SCTASK",
           "task": "TASK", "problem": "PRB"}


def record_link(value: str) -> str | None:
    if not isinstance(value, str) or len(value) > 500 or ".do?" not in value or any(ord(c) <= 32 for c in value):
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if url.fragment or not web_location(f"{url.scheme}://{url.netloc}"):
        return None
    path = f"{url.path}?{url.query}"
    if url.path == "/nav_to.do" and url.query.startswith("uri="):
        path = unquote(url.query[4:])
    match = _RECORD.fullmatch(path)
    if not match:
        return None
    return f"https://{url.netloc.lower()}/{match[1].lower()}.do?sys_id={match[2].lower()}"


class ServiceRecord:
    name = "servicenow_record"

    def lookup_keys(self, reference):
        link = record_link(reference)
        return (link, link[-32:]) if link else ()

    def matches(self, reference, repository, record):
        link = record_link(reference)
        if not link or record.type != "servicenow" or record_link(record.url) != link:
            return False
        table = urlsplit(link).path[1:-3]
        return bool(re.fullmatch(_PREFIX[table] + r"[0-9]{4,12}", record.key))
