"""A stop can always finish locally. Sending a notice or moving the tracker requires current access."""

from types import SimpleNamespace

from app.models import User, WorkItem
from app.services.secure_work import lifecycle_transitions
from app.services.team_notification import service
from app.services.workflow_runs import pause, product_owner_wait
from tests.services.governance.test_workflow_publication_authority import _run, revocations


@revocations
async def test_a_revoked_requester_cannot_notify_subscribers(db, monkeypatch, revoke):
    run = await _run(db)
    calls = []

    async def send(*args, **kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(service, "create_notification", send)
    await revoke(db, run)
    await product_owner_wait.wait_for_product_owner(db, run, SimpleNamespace(id="approval"))
    assert not calls
    assert not run.node_state.get("waiting", {}).get("product_owner_notified")


@revocations
async def test_a_stop_after_revocation_does_not_move_the_tracker(db, monkeypatch, revoke):
    run = await _run(db)
    actor = await db.get(User, run.requested_by)
    item = WorkItem(project_id=run.project_id, source_type="jira", source_key="TASK-1", title="Task")
    db.add(item)
    await db.flush()
    run.work_item_id = item.id
    calls = []

    async def move(*args, **kwargs):
        calls.append(kwargs)
        return {"status": "applied"}

    monkeypatch.setattr(lifecycle_transitions, "auto_transition_work_item", move)
    await revoke(db, run)
    await pause._block_work_item(db, run, actor)
    assert not calls
