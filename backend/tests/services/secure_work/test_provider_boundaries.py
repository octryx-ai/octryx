"""The shared host must not regain provider-specific routing or defaults."""

import re
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
COMPATIBILITY = {"compatibility/" + name + ".py" for name in ("knowledge", "security", "storage", "work")}


def test_provider_names_stay_in_packages_and_legacy_contracts():
    forbidden = re.compile(r"jira|servicenow|confluence", re.IGNORECASE)
    leaks = []
    for path in APP.rglob("*.py"):
        relative = path.relative_to(APP)
        if relative.parts[0] == "connector_packs" or relative.as_posix() in COMPATIBILITY:
            continue
        if forbidden.search(path.read_text(encoding="utf-8")):
            leaks.append(relative.as_posix())
    assert not leaks, sorted(leaks)
