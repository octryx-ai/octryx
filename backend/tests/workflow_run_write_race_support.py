"""Two workers that start the same external write at once, each on its own database session. Holds no tests."""

from __future__ import annotations

import asyncio

from app.models import WorkflowRun
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.platform.dispatch import read_outcome
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

WAIT_SECONDS = 20
OLD_REF = "octryxearlier"


async def seed_runs(factory, count=2, **fields):
    async with factory() as db:
        workspace = await seed_workspace(db)
        user = await seed_member(db, workspace_id=workspace)
        runs = [WorkflowRun(workflow_kind="phased", workflow_key="write-race", title="Case", requested_by=user,
                            project_id=workspace, status="running", current_node_id="act", node_state={"entry": 1},
                            context={}, **fields) for _ in range(count)]
        db.add_all(runs)
        await db.commit()
        return [run.id for run in runs]


async def add_earlier_write(factory, run_id, slot):
    async with factory() as db:
        run = await db.get(WorkflowRun, run_id)
        run.status = "completed"
        run.context = {external_writes.WRITES_KEY: {slot: {
            "state": "uncertain", "ref": OLD_REF, "at": "2026-01-01T00:00:00+00:00",
            "content": "digest of another text"}}}
        await db.commit()


class Race:

    def __init__(self, factory, workers=2):
        self.factory, self.sent = factory, []
        self.answer, self.together = asyncio.Event(), asyncio.Barrier(workers)

    async def _write(self, run_id, slot, content):
        async with self.factory() as db:
            run = await db.get(WorkflowRun, run_id)

            async def send(ref):
                self.sent.append(ref)
                if len(self.sent) > 1:
                    self.answer.set()
                await asyncio.wait_for(self.answer.wait(), WAIT_SECONDS)
                return read_outcome({"status": "ok"})

            async def lookup(ref):
                await db.commit()  # as a governed read does
                if ref != OLD_REF:
                    return None
                await asyncio.wait_for(self.together.wait(), WAIT_SECONDS)
                return {"comment_id": "1"}

            outcome = await external_writes.send_once(db, run, slot=slot, send=send, lookup=lookup, content=content)
            await db.commit()
            self.answer.set()
            return outcome

    async def run(self, *writes, content=None):
        return await asyncio.gather(*(self._write(run_id, slot, content) for run_id, slot in writes))


def assert_one_sent(race, outcomes):
    assert len(race.sent) == 1
    [stopped] = [outcome for outcome in outcomes if not outcome.ok]
    assert stopped.result["code"] == external_writes.UNCERTAIN_CODE and race.sent[0] in stopped.reason
