"""A fresh interpreter in which only the named provider packages are installed."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[2]
_INSTALL = """
import json
import app.connector_registry as registry
_all = registry._candidates
_only = {only!r}
if _only is not None:
    registry._candidates = lambda: (row for row in _all() if row[0] in _only)
    registry.providers.cache_clear()
"""
#: The words that name each provider an MCP text or an alert source could offer.
PROVIDER_WORDS = {
    "alertmanager": r"alertmanager|prometheus", "aws": r"aws|ec2|eks|rds|cloudwatch", "bitbucket": r"bitbucket",
    "confluence": r"confluence|cql", "datadog": r"datadog", "github": r"github", "gitlab": r"gitlab",
    "grafana": r"grafana", "jenkins": r"jenkins", "jira": r"jira|jql", "kubernetes": r"kubernetes|k8s|kubectl",
    "pagerduty": r"pagerduty", "sentry": r"sentry", "servicenow": r"servicenow|sysparm\w*|sys_id",
}


def probe(code: str, *only: str, full: bool = False) -> Any:
    installed = None if full else sorted(only)
    done = run_python_probe(_INSTALL.format(only=installed) + code + "\nprint('PROBE' + json.dumps(result))\n",
                            cwd=BACKEND)
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(row for row in done.stdout.splitlines() if row.startswith("PROBE"))
    return json.loads(line.removeprefix("PROBE"))


def named_providers(value: Any) -> set[str]:
    text = json.dumps(value).lower()
    return {key for key, words in PROVIDER_WORDS.items() if re.search(rf"(?<![a-z0-9])(?:{words})(?![a-z0-9])", text)}


__all__ = ["PROVIDER_WORDS", "named_providers", "probe"]
