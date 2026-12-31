"""Close reaches Jira only through the item's own active, matching intake; a connection alone enables nothing."""

from __future__ import annotations

import pytest
from sqlalchemy import update

from app.models import WorkItem, WorkItemSyncConfig
from tests.jira_task_list_support import dc_config, use_transport, workspace_jira
from tests.services.secure_work.test_work_item_status_close import API, DONE_OFFER, CloseJira, _open_item, _workflow


@pytest.mark.parametrize(("model", "values", "reason"), [
    (WorkItem, {"sync_config_id": None}, "write_back_disabled"),
    (WorkItem, {"source_instance": "other"}, "write_back_disabled"),
    (WorkItemSyncConfig, {"is_active": False}, "source_integration_inactive"),
    (WorkItemSyncConfig, {"sync_options_json": {"sync_mode": "dry_run_only"}}, "write_back_disabled"),
], ids=["unbound", "mismatched", "deactivated", "import-only"])
async def test_close_without_an_active_writing_intake_stays_local(client, auth_headers, db, monkeypatch, model,
                                                                  values, reason):
    jira = CloseJira(DONE_OFFER)
    use_transport(monkeypatch, jira.transport())
    project_id = await workspace_jira(db, dc_config(None))
    await _workflow(client, auth_headers, project_id, mode="execute", done_mapping={"sync_back": True})
    item_id = await _open_item(db, project_id)
    row_id = item_id if model is WorkItem else (await db.get(WorkItem, item_id)).sync_config_id
    await db.execute(update(model).where(model.id == row_id).values(**values))
    await db.commit()

    response = await client.post(f"{API}/work-items/{item_id}/close", headers=auth_headers, json={})

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["mode"], body["work_state"]) == ("local_only", "done")
    assert body["write_back"] == {"enabled": False, "reason": reason}
    assert jira.requests == [], "no request reaches Jira"
