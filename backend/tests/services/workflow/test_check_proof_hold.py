"""An emergency stop postpones a check proof: the attempt is not used, nothing is built, and the pass goes on with the
proposals of other Workspaces."""

from __future__ import annotations

import pytest

from app.models import CheckProposal, SafeModeState
from app.services.check_proposals import proof
from tests.services.workflow.test_check_proof import RULE, _setup

pytestmark = pytest.mark.asyncio


async def _stop(db, workspace_id):
    state = SafeModeState(project_id=workspace_id, state="active", reason="ticket storm")
    db.add(state)
    await db.flush()
    return state


async def test_a_held_proof_keeps_its_attempt_and_is_offered_after_the_resume(db, tmp_path, monkeypatch):
    proposal, _device, _approver, _before, _after, signature_of = await _setup(db, tmp_path, monkeypatch)
    state = await _stop(db, proposal.workspace_id)
    builds, real = [], proof._archives
    monkeypatch.setattr(proof, "_archives", lambda *args: builds.append(1) or real(*args))
    assert [await proof.prove_due(db, signature_of=signature_of) for _ in range(3)] == [0, 0, 0]
    await db.refresh(proposal)
    assert (proposal.proof, builds) == ({"state": "not_run"}, [])
    state.state = "off"
    await db.flush()
    assert await proof.prove_due(db, signature_of=signature_of) == 1
    await db.refresh(proposal)
    assert (proposal.proof["state"], proposal.proof["attempt"]) == ("running", 1)


async def test_a_held_retry_keeps_its_second_attempt(db, tmp_path, monkeypatch):
    proposal, _device, _approver, _before, _after, signature_of = await _setup(db, tmp_path, monkeypatch)
    waiting = {"state": "not_run", "reason": "the device did not finish", "attempt": 1, "retry": True}
    proposal.proof = dict(waiting)
    state = await _stop(db, proposal.workspace_id)
    assert await proof.prove_due(db, signature_of=signature_of) == 0
    await db.refresh(proposal)
    assert proposal.proof == waiting
    state.state = "off"
    await db.flush()
    assert await proof.prove_due(db, signature_of=signature_of) == 1
    await db.refresh(proposal)
    assert proposal.proof["attempt"] == 2


async def test_held_proposals_do_not_use_up_the_pass(db, tmp_path, monkeypatch):
    held, _device, _approver, _before, _after, signature_of = await _setup(db, tmp_path / "held", monkeypatch)
    more = [CheckProposal(workspace_id=held.workspace_id, signature_id="sig_env", state="proposed",
                          draft={"kind": "pattern", "rule": RULE, "summary": "s"}, message={}, proof={"state": "not_run"})
            for _ in range(proof.MAX_PER_PASS + 1)]
    db.add_all(more)
    await db.flush()
    free, _device, _approver, _before, _after, free_signature = await _setup(db, tmp_path / "free", monkeypatch)
    free.signature_id = "sig_free"
    await _stop(db, held.workspace_id)
    await db.flush()

    async def either(db_, ident):
        return await (free_signature if ident == "sig_free" else signature_of)(db_, ident)

    assert await proof.prove_due(db, signature_of=either) == 1
    for row in (held, *more, free):
        await db.refresh(row)
    assert free.proof["state"] == "running"
    assert all(row.proof == {"state": "not_run"} for row in (held, *more))
