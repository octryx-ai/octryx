"""One bounded, read-only operator export. Users cannot choose a path or URL to fetch."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

TICKET = re.compile(r"FN-[1-9][0-9]{0,8}")
REPOSITORY = re.compile(r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9_-]+){2,5}")
MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class Notebook:
    workspace: str
    repository: str
    notes: dict[str, dict[str, str]]
    kind: str = "fieldnotes"


def load(workspace: str) -> Notebook | None:
    path = Path(os.environ.get("FIELDNOTES_CATALOG", ""))
    if not workspace or not path.is_absolute() or not path.is_file():
        return None
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Field notes export too large")
    data = json.loads(raw)
    if data["workspace"] != workspace:
        return None
    repository = data["repository"]
    if not REPOSITORY.fullmatch(repository) or not isinstance(data["notes"], list):
        raise ValueError("Invalid field notes export")
    notes = {}
    for row in data["notes"]:
        key, title, body = row["id"], row["title"], row["text"]
        if not TICKET.fullmatch(key) or key in notes:
            raise ValueError("Invalid or duplicate field note id")
        if not all(isinstance(v, str) and v.strip() and "\x00" not in v for v in (title, body)):
            raise ValueError("Invalid field note")
        if len(title) > 200 or len(body) > 8000:
            raise ValueError("Field note too long")
        notes[key] = {"title": title, "description": body}
    return Notebook(workspace, repository, notes)
