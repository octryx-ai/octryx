"""An answer the result filter cannot check does not turn a write the API accepted into a refusal."""

from __future__ import annotations

import httpx
import pytest
from fastapi import HTTPException

from app.services.rest_connector.definitions import update_operation
from app.services.rest_connector.executor import execute_rest_tool
from app.services.secure_work.custom_rest import intake as rest_intake
from app.services.secure_work.custom_rest import write_back
from app.services.workflow_runs.platform.dispatch import read_outcome
from app.services.workflow_runs.platform.write_evidence import never_sent
from app.tools.results import annotate_tool_result_payload
from tests.custom_rest_work_intake_support import _draft, _items, _world, pages, ticket
from tests.egress_support import public_source_dns  # noqa: F401 - fixture
from tests.services.rest_connector.rest_connector_executor_support import _context
from tests.services.rest_connector.rest_connector_writes_support import (  # noqa: F401
    CREATE,
    LIST,
    _admin,
    _runs,
    _setup,
    api,
)

pytestmark = pytest.mark.usefixtures("public_source_dns")
FILTER = {"field": "group", "value": "G1"}
GRANT = {"role": "agent", "result_filter": FILTER}


async def _call(db, api, tool, arguments, answer):  # noqa: F811
    api.answer = lambda _request: answer
    return await execute_rest_tool(tool, arguments, _context(db, (await _admin(db)).id))


async def test_an_accepted_write_with_an_uncheckable_answer_is_unconfirmed_and_withheld(db, api):  # noqa: F811
    await _setup(db, grants=[GRANT])
    result = await _call(db, api, CREATE, {"body": {}}, httpx.Response(201, json="row of G2"))
    assert (result["code"], result["status_code"]) == ("request_failed", 201)
    assert "accepted" in result["error"] and "G2" not in str(result)
    (run,) = await _runs(db)
    assert (run.status, run.http_status) == ("failed", 201)
    assert not never_sent(read_outcome(annotate_tool_result_payload(CREATE, result, reason=result["code"])))


async def test_an_accepted_write_without_a_body_has_nothing_to_filter(db, api):  # noqa: F811
    await _setup(db, grants=[GRANT])
    result = await _call(db, api, CREATE, {"body": {}}, httpx.Response(204))
    assert (result["status_code"], result["record_count"]) == (204, 0) and "error" not in result


async def test_a_read_the_filter_cannot_check_stays_a_refusal(db, api):  # noqa: F811
    definition, operations = await _setup(db)
    await update_operation(db, definition["id"], operations["list_tickets"]["id"], {"grants": [GRANT]})
    result = await _call(db, api, LIST, {}, httpx.Response(200, json="row of G2"))
    assert result["code"] == "scope_filter_unavailable" and (await _runs(db))[0].status == "refused"


async def test_a_write_back_the_filter_cannot_check_is_no_refusal(db, api, monkeypatch):  # noqa: F811
    from app.models import RestApiOperation
    from app.services.secure_work.intake.setup import save_intake

    world = await _world(db)
    row = await save_intake(db, user=world.admin, project_id=world.project_id, draft=_draft(world))
    row.is_active = True
    pages(api, [ticket("T-1")])
    await rest_intake.run_intake(db, row=row, user=world.admin, dry_run=False)
    item = (await _items(db, world))["T-1"]
    definition = await write_back.definition_by_key(db, world.key)
    operation: RestApiOperation = await write_back.operation_of(db, definition, "set_status")
    await update_operation(db, definition.id, operation.id, {"grants": [{"role": "admin", "result_filter": FILTER}]})
    monkeypatch.setattr(write_back, "will_write", lambda *_args: True)
    api.requests.clear()
    api.answer = lambda _request: httpx.Response(200, json="done")
    preview = {"to_state": "done", "applied_by": {"person": True, "user_id": world.admin.id},
               "jira_sync_preview": {"target_status": "Resolved", "sync_back": True}}
    with pytest.raises(HTTPException) as unconfirmed:
        await write_back.execute_custom_rest_state_sync(db, item=item, workflow=None, preview=preview)
    assert (unconfirmed.value.status_code, unconfirmed.value.detail["code"]) == (502, "custom_rest_request_failed")
    assert len(api.requests) == 1
