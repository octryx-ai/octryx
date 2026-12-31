"""The lower contracts load in a fresh interpreter without any admin service."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("module", ["app.services.authorization.authority", "app.services.audit_trail.config_changes"])
def test_the_contract_loads_without_admin_services(module):
    code = (
        f"import sys, {module}\n"
        "print([m for m in sys.modules if m == 'app.services.admin' or m.startswith('app.services.admin.')])"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "[]"
