"""A worker's reports cover its own calendar day, not the UTC day."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.models import AgentWorker
from app.services.worker_shift.utils import local_day_so_far


@pytest.mark.parametrize(("timezone", "now", "start"), [
    ("Europe/Zurich", datetime(2026, 12, 24, 23, 30, tzinfo=UTC), datetime(2026, 12, 24, 23, tzinfo=UTC)),
    ("America/New_York", datetime(2026, 12, 25, 3, tzinfo=UTC), datetime(2026, 12, 24, 5, tzinfo=UTC)),
    ("Europe/Zurich", datetime(2026, 3, 29, 12, tzinfo=UTC), datetime(2026, 3, 28, 23, tzinfo=UTC)),  # clocks change
    ("not/a-zone", datetime(2026, 12, 25, 3, tzinfo=UTC), datetime(2026, 12, 25, tzinfo=UTC)),
])
def test_the_day_starts_at_local_midnight_and_ends_now(timezone, now, start):
    assert local_day_so_far(AgentWorker(name="Alex", timezone=timezone), now) == (start, now)
