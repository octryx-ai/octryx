"""A Claude Code device turn whose phase works from Workspace knowledge starts only with usable knowledge tools."""

import json

import httpx
import pytest

from octryx_claude import claude_lifecycle, claude_readiness, codex_mcp, device_session
from octryx_claude.codex_mcp import knowledge_refusal
from octryx_claude.device_session import SessionRefusedError
from octryx_claude.platform import HEADER_SESSION, HEADER_WORKFLOW_RUN, PlatformResult
from octryx_claude.state import CREDENTIAL_SET_DEVICE
from tests.device_jobs_support import FakeDriver, _manager, _offer, _settle
from tests.test_device_session_parity import CONTRACT, RUN, _platform, _prepare
from tests.test_device_session_parity import device_state as device_state

SERVER = "mcp__octryx-knowledge"
KNOWLEDGE = {"allow": ["read_workspace_file", "knowledge_search", "knowledge_read"], "deny": []}


def _registered(tools, **phase):
    contract = {**CONTRACT, "run": {"id": RUN, "branch": None},
                "phase": {"node_id": "evidence", "tools": tools, **phase}}
    return 200, {"state": "registered", "workflow_run_attach": {"state": "attached"}, "workflow_run": contract}


@pytest.fixture
def closed(monkeypatch):
    sessions = []
    monkeypatch.setattr(claude_lifecycle, "call_control_plane", lambda state, context, *_a, **_k: sessions.append(
        context.session_key) or PlatformResult("ok", state="finalized", status_code=200))
    return sessions


@pytest.fixture
def discovery(monkeypatch):
    requests, answer = [], {"status": 200, "tools": ["knowledge_search", "knowledge_read"]}

    def respond(request):
        requests.append(request)
        tools = [{"name": name} for name in answer["tools"]]
        return httpx.Response(answer["status"], json={"jsonrpc": "2.0", "id": 1, "result": {"tools": tools}})

    def check(state, context, _http, needed):
        assert state.credential_set == CREDENTIAL_SET_DEVICE
        with httpx.Client(transport=httpx.MockTransport(respond)) as http:
            return knowledge_refusal(state, context, http, needed)

    monkeypatch.setattr(codex_mcp, "get_access_token", lambda *_a, **_k: "device-mcp")
    monkeypatch.setattr(claude_readiness, "knowledge_refusal", check)
    return requests, answer


@pytest.mark.parametrize(("status", "tools", "reason"), [
    (403, [], "http_403"), (503, [], "http_503"), (200, [], "no_read_tools"),
    (200, ["workflow_confirm"], "no_read_tools"),
    (200, ["work_item_context"], "missing_phase_tools"),
    (200, ["knowledge_read"], "missing_phase_tools"),
    (200, ["knowledge_search"], "missing_phase_tools"),
    (200, ["tool_search", "tool_call"], "missing_phase_tools"),
])
@pytest.mark.parametrize("phase", [{}, {"shell": "free"}, {"capability_class": "change"}])
def test_a_knowledge_phase_never_starts_without_its_tools(device_state, tmp_path, monkeypatch, discovery, closed,
                                                          status, tools, reason, phase):
    requests, answer = discovery
    answer.update(status=status, tools=tools)
    monkeypatch.setattr(device_session, "_start_signer", lambda *_a, **_k: pytest.fail("the turn went on"))
    with _platform([], register=_registered(KNOWLEDGE, **phase)) as http, pytest.raises(SessionRefusedError) as refused:
        _prepare(device_state, tmp_path, http)
    assert refused.value.code == f"platform_tools_unavailable_{reason}"
    assert len(requests) == len(closed) == 1


def test_a_knowledge_phase_starts_once_its_tools_are_listed(device_state, tmp_path, discovery, closed):
    requests, _ = discovery
    with _platform([], register=_registered(KNOWLEDGE)) as http:
        prepared = _prepare(device_state, tmp_path, http)
    started_open = closed == []
    prepared.close()
    [request] = requests
    assert request.headers[HEADER_SESSION] == prepared.session_key and request.headers[HEADER_WORKFLOW_RUN] == RUN
    assert json.loads(request.content)["method"] == "tools/list" and started_open


@pytest.mark.parametrize("deny", [[SERVER], [f"{SERVER}__*"], [f"{SERVER}__knowledge_read"],
                                  [f"{SERVER}__knowledge_search", f"{SERVER}__knowledge_read"]])
def test_tools_the_workspace_policy_denies_do_not_count_as_ready(device_state, tmp_path, monkeypatch, discovery, closed,
                                                                 deny):
    policy = PlatformResult("ok", state="allowed", status_code=200,
                            body={"state": "allowed", "permissions": {"deny": deny}})
    real = device_session.call_control_plane
    monkeypatch.setattr(device_session, "call_control_plane", lambda state, context, method, path, **options: policy
                        if path == "/client-policy" else real(state, context, method, path, **options))
    with _platform([], register=_registered(KNOWLEDGE)) as http, pytest.raises(SessionRefusedError) as refused:
        _prepare(device_state, tmp_path, http)
    assert refused.value.code == "platform_tools_unavailable_permission_denied"
    assert discovery[0] == [] and len(closed) == 1


@pytest.mark.parametrize("tools", [None, {"allow": ["run_test_suite"], "deny": []},
                                   {"allow": ["knowledge_search"], "deny": ["knowledge_search"]}])
def test_a_phase_without_knowledge_starts_without_a_check(device_state, tmp_path, monkeypatch, tools):
    monkeypatch.setattr(claude_readiness, "knowledge_refusal", lambda *_: pytest.fail("unexpected check"))
    with _platform([], register=_registered(tools)) as http:
        _prepare(device_state, tmp_path, http).close()


def test_a_chat_turn_without_a_run_starts_without_a_check(device_state, tmp_path, monkeypatch):
    monkeypatch.setattr(claude_readiness, "knowledge_refusal", lambda *_: pytest.fail("unexpected check"))
    with _platform([], register=(200, {"state": "registered"})) as http:
        _prepare(device_state, tmp_path, http, run="").close()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["default", "bypassPermissions"])
async def test_the_platform_gets_the_reason_and_no_agent_runs(device_state, tmp_path, discovery, closed, mode):
    discovery[1].update(status=403)
    driver = FakeDriver()

    def prepare(state, **options):
        with _platform([], register=_registered(KNOWLEDGE)) as http:
            return device_session.prepare_session(state, **{**options, "http": http})

    manager, channel, repo = _manager(device_state, tmp_path, driver=driver, prepare=prepare)
    await manager.handle("job_offer", _offer(repo, workflow_run_id=RUN, permission_mode=mode, builtin_tools=["Read"]))
    await _settle(manager)
    assert channel.of("job_rejected") == [{"turn_id": "t1", "reason": "platform_tools_unavailable_http_403"}]
    assert driver.calls == [] and channel.of("job_accepted") == []


def test_registered_phase_reaches_codex_thread_check(device_state, tmp_path, monkeypatch):
    from pathlib import Path

    from octryx_claude import codex_driver, platform
    from tests.test_device_session_parity import BASE

    monkeypatch.setattr(device_session.model_picker, "codex_model", lambda *_: ("test-model", ""))

    monkeypatch.setattr(codex_driver, "resolve_codex", lambda: "/usr/local/bin/codex")
    monkeypatch.setattr(platform, "call_control_plane", lambda *a, **kw: PlatformResult(
        "ok", state="finalized", status_code=200))
    with _platform([], register=_registered(KNOWLEDGE)) as http:
        prepared = device_session.prepare_session(
            device_state, base_url=BASE, workspace_id="ws-1", profile="governed", folder=str(tmp_path),
            http=http, shim=Path("/bin/octryx-claude"), workflow_run=RUN, engine="codex")
    try:
        assert prepared.extra["phase_knowledge"] == ("knowledge_read", "knowledge_search")
    finally:
        prepared.close()
