"""An acknowledged phase survives a lost reply even once the device is idle again."""

import pytest

from app.models import WorkflowRun
from app.services.workflow_runs.octryx.continuation import continue_on_device
from app.services.workflow_runs.octryx.continuation_marker import CONTEXT_KEY
from tests.scripted_pool_support import scripted_pool  # noqa: F401
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _hub, _jobs  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.committed_db
@pytest.mark.usefixtures("scripted_pool")
async def test_reloading_the_acknowledged_entry_does_not_start_a_second_turn(db):
    admin, _, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    run_id = run.id
    original = (job.id, job.turn_id, job.turn_count)
    await db.commit()

    job.status = "idle"
    await db.commit()
    db.expunge_all()
    restored = await db.get(WorkflowRun, run_id)
    assert restored.context[CONTEXT_KEY]["state"] == "started"
    assert await continue_on_device(db, restored) is None
    await db.commit()
    [after] = await _jobs(db, thread)
    assert (after.id, after.turn_id, after.turn_count) == original
    assert after.status == "idle"
