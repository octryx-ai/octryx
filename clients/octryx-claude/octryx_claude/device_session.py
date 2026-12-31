"""One device job turn as an ordinary octryx-claude session: only the prompt source changes."""

from __future__ import annotations

import contextlib
import io
import logging
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from octryx_claude import contract_notices, launch_process, launch_settings

from . import (
    claude_lifecycle,
    claude_readiness,
    codex_lifecycle,
    launch,
    model_picker,
    presence_heartbeat,
    run_contract,
    signer,
    workspace_prep,
)
from .device_session_steps import (
    TIMEOUT,
    _codes,
    child_env,
    policy_refusal,
    register,
    session_extra,
    session_settings,
)
from .platform import PlatformResult, SessionContext, call_control_plane, valid_header_value
from .snapshot import run_code_intelligence
from .state import CREDENTIAL_SET_DEVICE, LocalState

logger = logging.getLogger("octryx_claude.device")
# The server's refusals of a reported repository that end any device turn (``agent_gateway.repository_root``).
REPOSITORY_REFUSALS = frozenset({"folder_not_allowed_on_device", "repository_root_missing"})
# A workflow run id (UUID) a device job carries.
_RUN_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


PIPELINE_DONE = "pipeline_done"
HANDS_ON_DONE = "hands_on_done"
# The job ran the run's git work in the main folder (``work_git``: item worktrees, merges); no agent turn follows.
WORK_GIT_DONE = "work_git_done"


class SessionRefusedError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class PreparedSession:
    session_key: str
    cli_path: str
    settings_path: Path
    mcp_path: Path
    env: dict[str, str]
    profile: str
    model: str = ""
    signer: Any = None
    extra: dict[str, Any] = field(default_factory=dict)
    lifetime: contextlib.ExitStack | None = None
    outcome: codex_lifecycle.Outcome | None = None

    def close(self) -> None:
        try:
            if self.signer is not None:
                self.signer.close()
                self.signer = None
        finally:
            if self.lifetime is not None:
                self.lifetime.close()
                self.lifetime = None


def prepare_local(state: LocalState, name: str) -> PreparedSession:
    from . import local_profiles  # noqa: PLC0415

    profile = local_profiles.find(state, name)
    if profile is None:
        raise SessionRefusedError("profile_unavailable_on_device")
    cli_path, _ = _resolve_engine(state, profile=f"local:{name}", model="", engine="")
    return PreparedSession(session_key=str(uuid.uuid4()), cli_path=cli_path, settings_path=Path(),
                           mcp_path=Path(), env=local_profiles.profile_env(profile), profile=f"local:{name}",
                           extra={"local": True, "state_root": str(state.root)})


def _bind_repository(state: LocalState, context: SessionContext, folder: str, http: httpx.Client, *,
                     run_repository: bool) -> None:
    out = io.StringIO()
    outcome = run_code_intelligence(state, context, folder, http=http, out=out)
    logger.info("%s", out.getvalue().strip())
    if outcome.state == "off" and ((context.workflow_run and run_repository) or outcome.code in REPOSITORY_REFUSALS):
        code = outcome.code or "unbound"
        raise SessionRefusedError((code if code.startswith(("repository_", "folder_")) else f"repository_{code}")[:80])


SUBAGENT_MODEL_ENV = "CLAUDE_CODE_SUBAGENT_MODEL"


def subagents_follow_the_turn(model_vars: dict[str, str], *, model: str, workflow_run: str) -> dict[str, str]:
    # Otherwise sub-agents run on the device's 'main' alias (Opus); settings env outranks the child env.
    if workflow_run and model:
        return {**model_vars, SUBAGENT_MODEL_ENV: model}
    return model_vars


CLAUDE_MODEL_PREFIX = "claude-"


def _resolve_engine(state: LocalState, *, profile: str, model: str, engine: str) -> tuple[str, str]:
    if engine == "codex":
        from .codex_driver import CodexUnavailableError, resolve_codex  # noqa: PLC0415

        try:
            claude = resolve_codex()
        except CodexUnavailableError as exc:
            raise SessionRefusedError(exc.code) from exc
        from .codex_seat import logged_in  # noqa: PLC0415

        # Codex's seat is the person's own ChatGPT login (``codex_seat``), never a Claude subscription.
        if profile == launch_process.PROFILE_SEAT and not logged_in(claude, state.root):
            raise SessionRefusedError("codex_seat_not_logged_in")
        if profile == launch_process.PROFILE_SEAT and (not model or model.startswith(CLAUDE_MODEL_PREFIX)):
            # A phase's fixed Claude model (epic-delivery implements on claude-haiku-5-5) means nothing to ChatGPT:
            # the Codex seat runs on the device's own choice (``codex_seat_model`` in the launcher config), else on
            # Codex's default model.
            model = str(state.config().get("codex_seat_model") or "")
        return claude, model
    try:
        return launch.resolve_claude(), model
    except launch.LaunchRefusedError as exc:
        raise SessionRefusedError(exc.code) from exc


def _platform_work(device_creds: LocalState, context: SessionContext, contract: Any, folder: str, *,
                   http: httpx.Client, model: str) -> Any:
    # The run's branch and test environment in the job folder before the agent starts (the platform decides).
    contract, refused = workspace_prep.prepare_for_session(device_creds, context, contract, folder, http=http,
                                                           runtime="device", timeout=TIMEOUT)
    if refused:
        raise SessionRefusedError(refused)
    # The run's git work in the main folder (item worktrees, merges), when the platform asks for it: no agent.
    from . import work_git  # noqa: PLC0415

    if work_git.pending(contract) is not None:
        trailer = launch.run_attribution(model, contract)["commit"]
        work_git.run_for_session(device_creds, context, contract, folder, http=http, trailer=trailer)
        raise SessionRefusedError(WORK_GIT_DONE)
    # The run's CI pipeline, when the platform waits for it: the declared commands, no agent (``pipeline``).
    from . import pipeline  # noqa: PLC0415

    ran = pipeline.pending(contract) is not None
    try:
        contract = pipeline.run_for_session(device_creds, context, contract, folder, http=http)
    except pipeline.ReportLostError as lost:
        raise SessionRefusedError(lost.code) from None  # transient: the platform offers the turn once more
    if ran and not (contract or {}).get("phase"):
        # The pipeline was this job's work; the run went on to a server step (the review). No agent turn with the
        # stale prompt ("nothing to do" turns after every pipeline); a red pipeline's next building
        # pass starts as its own continuation.
        raise SessionRefusedError(PIPELINE_DONE)
    # The run's hands-on test: the built app used in Chrome from the platform's scenarios, no agent.
    from . import hands_on  # noqa: PLC0415

    tested = hands_on.pending(contract) is not None
    try:
        contract = hands_on.run_for_session(device_creds, context, contract, folder, http=http)
    except pipeline.ReportLostError as lost:
        raise SessionRefusedError(lost.code) from None
    if tested and not (contract or {}).get("phase"):
        raise SessionRefusedError(HANDS_ON_DONE)  # green: the run went on to the review
    return contract


def _start_signer(state: LocalState, device_creds: LocalState, context: SessionContext, session_key: str,
                  folder: str, http: httpx.Client, *, run_repository: bool = True) -> Any:
    hook_key = signer.new_hook_key()
    keyed = call_control_plane(device_creds, context, "POST", "/sessions/hook-key", http=http, timeout=TIMEOUT,
                               body={"hook_key": signer.encode_hook_key(hook_key), "state_root": str(state.root)})
    if keyed.outcome != "ok" or keyed.state != "registered":
        raise SessionRefusedError(f"hook_key_{_codes(keyed)}"[:80])
    _bind_repository(device_creds, context, folder, http, run_repository=run_repository)
    try:
        return signer.start_signer(state, session_key, hook_key)
    except signer.SignerUnavailableError as exc:
        raise SessionRefusedError(f"hook_signer_{exc.code}"[:80]) from exc


def _session_models(state: LocalState, policy: PlatformResult, profile: str, engine: str,
                    model: str) -> tuple[dict[str, str], str]:
    if refused := policy_refusal(policy, profile=profile, model=model, engine=engine):
        raise SessionRefusedError(refused)
    config = state.config()
    aliases = launch.configured_aliases(config)
    if engine == "codex" and profile == launch_process.PROFILE_GOVERNED:
        model, reason = model_picker.codex_model(policy.body, config, model)
        if reason:
            raise SessionRefusedError(reason)
    if engine != "codex" and profile == launch_process.PROFILE_GOVERNED:
        resolved = model_picker.governed_aliases(policy.body, aliases, model)
        if resolved is None:
            raise SessionRefusedError("model_not_offered")
        aliases = resolved
        if "models" in policy.body:
            model = aliases["main"]
    return aliases, model


def _validate_session(profile: str, workflow_run: str, workspace_id: str) -> None:
    if profile not in launch_process.PROFILES:
        raise SessionRefusedError("profile_invalid")
    if workflow_run and not _RUN_ID.match(workflow_run):
        raise SessionRefusedError("workflow_run_invalid")
    if not valid_header_value(workspace_id):
        raise SessionRefusedError("workspace_id_invalid")


def _enter_lifetime(lifetime: contextlib.ExitStack, device_creds: LocalState, context: SessionContext,
                    engine: str) -> codex_lifecycle.Outcome:
    lifecycle = codex_lifecycle if engine == "codex" else claude_lifecycle
    outcome = lifetime.enter_context(lifecycle.lifetime(device_creds, context))
    outcome.reason = "process_error"  # until the turn reports its result
    if engine != "codex":  # the Codex lifetime brings its own heartbeat
        lifetime.enter_context(presence_heartbeat.running(device_creds, context))
    return outcome


def prepare_session(state: LocalState, *, base_url: str, workspace_id: str, profile: str, folder: str,
                    http: httpx.Client, shim: Path, model: str = "", workflow_run: str = "",
                    job_id: str = "", engine: str = "") -> PreparedSession:
    _validate_session(profile, workflow_run, workspace_id)
    claude, model = _resolve_engine(state, profile=profile, model=model, engine=engine)
    device_creds = state.with_credential_set(CREDENTIAL_SET_DEVICE)
    session_key = str(uuid.uuid4())
    context = SessionContext(base_url, session_key, workspace_id, "", workflow_run)
    policy = call_control_plane(device_creds, context, "GET", "/client-policy", http=http, timeout=TIMEOUT)
    aliases, model = _session_models(state, policy, profile, engine, model)
    registered = register(state, device_creds, context, profile=profile, job_id=job_id, engine=engine, http=http)
    if registered.outcome != "ok" or registered.state != "registered":
        raise SessionRefusedError(f"registration_{_codes(registered)}"[:80])
    with contextlib.ExitStack() as lifetime:
        outcome = _enter_lifetime(lifetime, device_creds, context, engine)
        contract = run_contract.remember(device_creds, session_key, registered.body) if workflow_run else None
        contract_notices.remember_platform_agent(device_creds, session_key, registered.body)
        if workflow_run and not contract:
            raise SessionRefusedError("workflow_run_not_attached")
        contract = _platform_work(device_creds, context, contract, folder, http=http, model=model)
        seat_credential = ""
        if profile == launch_process.PROFILE_SEAT:
            seat_credential = registered.body.get("seat_credential")
            if not launch.valid_seat_credential(seat_credential):
                raise SessionRefusedError("registration_invalid_response")
        model_vars = subagents_follow_the_turn(launch.model_env(
            base_url=base_url, session_key=session_key, workspace_id=workspace_id, work_item="", aliases=aliases,
            seat_credential=seat_credential, workflow_run=workflow_run), model=model, workflow_run=workflow_run)
        settings, trailer = session_settings(shim=shim, state=state, model_vars=model_vars, policy=policy,
                                             base_url=base_url, profile=profile, model=model, workflow_run=workflow_run,
                                             contract=contract)
        if refused := claude_readiness.phase_refusal(
                device_creds, context, contract, settings["permissions"]["deny"], check_connection=engine != "codex"):
            raise SessionRefusedError(refused)
        mcp = launch_settings.build_mcp_config(shim=shim, base_url=base_url)
        settings_path, mcp_path = launch_process.write_session_files(state.session_dir(session_key), settings, mcp)
        env = child_env(state=state, model_vars=model_vars, profile=profile, base_url=base_url, session_key=session_key,
                        workspace_id=workspace_id, workflow_run=workflow_run, shim=shim, contract=contract,
                        folder=folder)
        extra = session_extra(state=state, device_creds=device_creds, context=context, policy=policy, settings=settings,
                              trailer=trailer, base_url=base_url, session_key=session_key, workspace_id=workspace_id,
                              workflow_run=workflow_run, shim=shim, engine=engine, profile=profile,
                              seat_credential=seat_credential)
        # Bind handoff permission to this turn's registered phase. Stop may already expose the next phase.
        phase = (contract or {}).get("phase") or {}
        extra["phase_knowledge"] = tuple(sorted(claude_readiness.phase_knowledge(contract)))
        extra["workflow_capability"] = phase.get("capability_class") if isinstance(phase, dict) else None
        hook_signer = _start_signer(state, device_creds, context, session_key, folder, http,
                                    run_repository=bool(((contract or {}).get("run") or {}).get("branch")))
        prepared = PreparedSession(session_key=session_key, cli_path=claude, settings_path=settings_path,
                                   mcp_path=mcp_path, env=env, profile=profile, model=model, signer=hook_signer,
                                   extra=extra, outcome=outcome)
        prepared.lifetime = lifetime.pop_all()
        return prepared


__all__ = [
    "PreparedSession",
    "SessionRefusedError",
    "prepare_session",
]
