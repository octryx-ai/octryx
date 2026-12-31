"""The contract modules need no entry in the slop baseline."""

from __future__ import annotations

from pathlib import Path

import app.tool_contracts as contracts
from tests.guards._slop_patterns import slop_counts
from tests.guards._support import REPO_ROOT


def test_the_contracts_have_no_slop_pattern() -> None:
    assert slop_counts(REPO_ROOT, sorted(Path(contracts.__file__).parent.glob("*.py"))) == {}
