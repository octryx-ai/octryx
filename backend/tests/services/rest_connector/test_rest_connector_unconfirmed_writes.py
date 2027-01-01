"""The answer to a redirected or retried request never stands in for the answer to the write before it."""

from __future__ import annotations

import httpx
import pytest

from app.services.outbound_egress import EgressRefusedError
from app.services.rest_connector import http_call
from app.services.rest_connector.connections import create_connection
from app.services.rest_connector.definitions import create_definition, update_operation
from app.services.rest_connector.executor import execute_rest_tool
from app.services.workflow_runs.platform.dispatch import read_outcome
from app.services.workflow_runs.platform.write_evidence import never_sent
from app.tools.results import annotate_tool_result_payload
from tests.egress_support import public_source_dns  # noqa: F401 - fixture
from tests.services.rest_connector.rest_connector_executor_support import _context
from tests.services.rest_connector.rest_connector_writes_support import (  # noqa: F401
    CREATE,
    LIST,
    UPDATE,
    _admin,
    _runs,
    _setup,
    api,
    fresh_view,
)
from tests.support.rest_connector_support import API

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("public_source_dns")]
CSRF = {"fetch": True, "header": "x-csrf-token"}
REDIRECTS = [301, 302, 303, 307, 308]


def _script(api, *answers):  # noqa: F811
    left = iter(answers)

    def answer(_request):
        item = next(left)
        if isinstance(item, Exception):
            raise item
        return item

    api.answer = answer


def _moved(status, location=f"{API}/tickets/T-1"):
    return httpx.Response(status, headers={"location": location})


async def _call(db, tool, arguments):
    result = await execute_rest_tool(tool, arguments, _context(db, (await _admin(db)).id))
    return annotate_tool_result_payload(tool, result, reason=result.get("code"))


async def _create(db):
    return await _call(db, CREATE, {"body": {"title": "a"}})


async def _update(db):
    return await _call(db, UPDATE, {"id": "7", "body": {}})


async def _idempotent_update(db):
    definition, operations = await _setup(db)
    await update_operation(db, definition["id"], operations["update_ticket"]["id"], {"idempotent": True})


def _methods(api):  # noqa: F811
    return [request.method for request in api.requests]


def _unconfirmed(result):
    assert result["code"] == "request_failed" and "status_code" not in result, result
    assert result["run"]["http_status"] is None and result["run"]["status"] == "failed"
    assert "may have been carried out" in result["error"]
    assert not never_sent(read_outcome(result))


@pytest.mark.parametrize("status", REDIRECTS)
async def test_a_write_is_never_followed_and_its_redirect_confirms_nothing(db, api, status):  # noqa: F811
    _script(api, _moved(status), _moved(status))
    await _setup(db)
    _unconfirmed(await _create(db))
    _unconfirmed(await _update(db))
    assert _methods(api) == ["POST", "PUT"]


@pytest.mark.parametrize("status", REDIRECTS)
async def test_an_idempotent_write_is_not_replayed_by_a_redirect(db, api, status):  # noqa: F811
    _script(api, _moved(status))
    await _idempotent_update(db)
    _unconfirmed(await _update(db))
    assert _methods(api) == ["PUT"]


async def test_a_login_page_does_not_confirm_a_write(db, api):  # noqa: F811
    _script(api, httpx.Response(200, html="<html>Log in</html>"))
    await _setup(db)
    _unconfirmed(await _create(db))


@pytest.mark.parametrize("status", [303, 307])
async def test_a_redirect_without_a_target_is_not_followed(db, api, status):  # noqa: F811
    _script(api, httpx.Response(status))
    await _setup(db)
    _unconfirmed(await _create(db))
    assert _methods(api) == ["POST"]


@pytest.mark.parametrize(("first", "confirmed"), [(503, False), (429, True)])
async def test_a_refused_retry_counts_only_after_a_refused_first_attempt(db, api, first, confirmed):  # noqa: F811
    _script(api, httpx.Response(first), httpx.Response(404))
    await _idempotent_update(db)
    result = await _update(db)
    if confirmed:
        assert result["status_code"] == 404 and never_sent(read_outcome(result))
    else:
        _unconfirmed(result)
    assert _methods(api) == ["PUT", "PUT"]


async def test_an_exhausted_retry_keeps_the_answered_status(db, api):  # noqa: F811
    _script(api, *(httpx.Response(503) for _ in range(3)))
    await _idempotent_update(db)
    result = await _update(db)
    assert (result["code"], result["status_code"]) == ("http_error", 503)
    assert not never_sent(read_outcome(result))


async def test_an_egress_refusal_proves_only_an_untouched_target(db, api):  # noqa: F811
    refusal = EgressRefusedError("private_address_not_allowlisted")
    _script(api, refusal)
    await _idempotent_update(db)
    result = await _create(db)
    assert result["code"] == "egress_refused" and never_sent(read_outcome(result))
    _script(api, httpx.Response(503), refusal)
    _unconfirmed(await _update(db))


async def test_a_token_demand_of_a_redirect_target_does_not_repeat_the_write(db, api):  # noqa: F811
    admin = await _admin(db)
    definition = await create_definition(db, {
        "key": "desk", "name": "Desk", "auth": {"scheme": "none", "csrf": CSRF},
        "operations": [{"op_key": "create_ticket", "method": "POST", "path": "/tickets"}]}, actor_user_id=admin.id)
    await create_connection(db, definition["id"], {"base_url": API})
    await update_operation(db, definition["id"], definition["operations"][0]["id"],
                           {"enabled": True, "grants": [{"role": "agent"}]})
    token = httpx.Response(200, headers={"x-csrf-token": "T1"})
    demanded = httpx.Response(403, headers={"x-csrf-token": "Required"})
    _script(api, token, _moved(303), demanded)
    _unconfirmed(await _call(db, CREATE, {}))
    assert _methods(api) == ["GET", "POST"]


@pytest.mark.parametrize("status", [303, 307])
async def test_a_read_keeps_the_status_behind_a_redirect(db, api, status):  # noqa: F811
    _script(api, _moved(status), httpx.Response(404))
    await _setup(db)
    result = await execute_rest_tool(LIST, {}, _context(db, (await _admin(db)).id))
    assert (result["code"], result["status_code"]) == ("http_error", 404)
    assert (await _runs(db))[0].http_status == 404


async def test_a_post_declared_as_a_read_still_follows_a_redirect(db, api):  # noqa: F811
    _script(api, _moved(307), httpx.Response(200, json={"items": []}), _moved(307), httpx.Response(404))
    definition, operations = await _setup(db)
    await update_operation(db, definition["id"], operations["create_ticket"]["id"], {"read_only": True})
    assert (await _create(db))["status_code"] == 200
    assert (await _create(db))["status_code"] == 404
    assert _methods(api) == ["POST"] * 4 and api.requests[1].content == api.requests[0].content


async def test_a_303_after_a_post_that_reads_is_followed_without_its_body(db, api):  # noqa: F811
    _script(api, _moved(303), httpx.Response(200, json={"id": "T-1"}))
    definition, operations = await _setup(db)
    await update_operation(db, definition["id"], operations["create_ticket"]["id"], {"read_only": True})
    assert (await _create(db))["data"] == {"id": "T-1"}
    followed = api.requests[1]
    assert followed.method == "GET" and followed.content == b""
    assert not {"content-length", "content-type", "transfer-encoding"} & set(followed.headers)


async def test_a_caller_that_declares_nothing_gets_the_rule_for_writes():
    requests = []

    def answer(request):
        requests.append(request.method)
        return httpx.Response(307, headers={"location": "/b"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        with pytest.raises(http_call.WriteUnconfirmedError):
            await http_call.send(client, client.build_request("POST", f"{API}/a"), timeout=1)
    assert requests == ["POST"]
