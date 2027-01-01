from datetime import date, timedelta

import pytest
from octryx_knowledge.verification import review_reason


@pytest.mark.parametrize(("key", "days", "retired", "expected"), [
    ("original", 2, False, "current"),
    ("original", None, False, "current"),
    ("original", 0, False, "expired"),
    ("original", -1, False, "expired"),
    ("new", 2, False, "changed"),
    (None, 2, False, "changed"),
    ("new", -1, True, "retired"),
])
def test_due_reason(key, days, retired, expected):
    today = date(2026, 4, 1)
    until = today + timedelta(days=days) if days is not None else None
    assert review_reason(verified_key="original", current_key=key, today=today,
                         valid_until=until, retired=retired) == expected
