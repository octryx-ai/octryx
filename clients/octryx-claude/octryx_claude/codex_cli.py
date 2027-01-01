"""``octryx codex``: Codex CLI in the terminal, governed like ``octryx claude``."""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
import uuid
from collections.abc import Iterator, Sequence
from types import SimpleNamespace

import httpx

from . import (
    answer_quality,
    cli_session,
    codex_config,
    codex_driver,
    codex_lifecycle,
    codex_mcp,
    codex_seat,
    codex_trust,
    engine_choice,
    launch,
    launch_process,
    model_picker,
    signer,
    status_block,
    supervisor,
    workspace_prep,
)
from .cli_session import SHIM, engine_refusal, session_target
from .platform import SessionContext, call_control_plane
from .state import LocalState

REFUSED_ARGS = ("--dangerously-bypass-approvals-and-sandbox", "--yolo", "-c", "--config", "--profile", "-p",
                "--oss", "--local-provider", "--ignore-rules", "--sandbox", "-s", "--full-auto")


def parser() -> argparse.ArgumentParser:
    built = argparse.ArgumentParser(prog="octryx codex",
                                    usage="octryx codex [--workspace ID|NAME] [--model ALIAS] "
                                          "[--knowledge-only] [-- <codex args>]")
    built.add_argument("--knowledge-only", action="store_true", help="exec with Octryx knowledge reads only")
    built.add_argument("--workspace", default="")
    built.add_argument("--work-item", default="")
    built.add_argument("--model", action="append", help="a Workspace model alias (default: codex_model)")
    built.add_argument("--profile", choices=("governed", "seat"), default="governed",
                       help="governed (default): the Workspace's models; seat: your own ChatGPT login")
    return built


def refused_arg(codex_args: Sequence[str]) -> str:
    for arg in codex_args:
        name = arg.split("=", 1)[0]
        if name in REFUSED_ARGS:
            return name
        # A short flag takes its value attached too: -csandbox_mode=..., -sdanger-full-access.
        attached = next((flag for flag in REFUSED_ARGS if len(flag) == 2 and arg.startswith(flag)), "")
        if attached:
            return attached
    return ""


def seat_command(argv: Sequence[str], state: LocalState) -> int | None:
    if argv[:1] not in (["login"], ["status"]):
        return None
    try:
        codex = codex_driver.resolve_codex()
    except codex_driver.CodexUnavailableError as exc:
        return cli_session.fail(exc.hint())
    if argv[0] == "login":
        sys.stderr.write("octryx: Codex's own login for your ChatGPT account (the launcher never sees the token)\n")
        return codex_seat.login(codex, state.root, device_auth="--device-auth" in argv[1:])
    seat = "logged in" if codex_seat.logged_in(codex, state.root) else "not logged in (run: octryx codex login)"
    print(f"codex:      {codex}\nseat login: {seat}")
    return 0


def _model_flags(native: Sequence[str]) -> list[str]:
    models = []
    for index, arg in enumerate(native):
        if arg == "--":
            break
        if arg in ("--model", "-m"):
            models.append(native[index + 1] if index + 1 < len(native) else "")
        elif arg.startswith("--model="):
            models.append(arg.partition("=")[2])
        elif arg.startswith("-m"):
            models.append(arg[2:].removeprefix("="))
    return models


def _knowledge_exec(args: Sequence[str]) -> bool:
    options = {"--json", "--ephemeral", "--skip-git-repo-check"}
    return (len(args) >= 2 and args[0] == "exec" and set(args[1:-1]) <= options
            and bool(args[-1].strip()) and not args[-1].startswith("-") and args[-1] not in ("resume", "review"))


def run(argv: Sequence[str], state: LocalState) -> int:
    handled = seat_command(argv, state)
    if handled is not None:
        return handled
    own, codex_args = list(argv), []
    if "--" in own:
        split = own.index("--")
        own, codex_args = own[:split], own[split + 1:]
    args = parser().parse_args(own)
    if args.knowledge_only and not _knowledge_exec(codex_args):
        return cli_session.fail("use --knowledge-only -- exec [--json] [--ephemeral] PROMPT")
    if bad := refused_arg(codex_args):
        return cli_session.fail(
            f"denied: flag_not_allowed ({bad}: the platform sets Codex's provider, config and sandbox)")
    models = (args.model or []) + _model_flags(codex_args)
    if len(models) > 1 or (models and not model_picker.valid_model_id(models[0])):
        return cli_session.fail("session not started: specify one valid --model alias")
    args.model = models[0] if models else ""
    opened = open_session(args, state)
    if isinstance(opened, int):
        return opened
    codex, context, prepared, label = opened
    if args.knowledge_only:
        answer_quality.instructions(state.session_dir(context.session_key), codex_args[-1])
        codex_args[-1] = answer_quality.guide_job(codex_args[-1])
        prepared.extra.update(knowledge_only=True, permission_mode="plan")
    return _run_session(state, codex, context, prepared, label, codex_args)


def open_session(args: argparse.Namespace,
                 state: LocalState) -> tuple[str, SessionContext, SimpleNamespace, str] | int:
    target = session_target(args, state)
    if isinstance(target, int):
        return target
    base_url, workspace_id, label = target
    if refused := engine_refusal(state, base_url, workspace_id, engine_choice.CODEX):
        return cli_session.fail(refused)
    try:
        codex = codex_driver.resolve_codex()
    except codex_driver.CodexUnavailableError as exc:
        return cli_session.fail(exc.hint())
    work_item = str(args.work_item or state.config().get("work_item") or "")
    session_key = str(uuid.uuid4())
    context = SessionContext(base_url, session_key, workspace_id, work_item)
    with httpx.Client() as http:
        policy = call_control_plane(state, context, "GET", "/client-policy", http=http, timeout=15.0)
    if not status_block.policy_ok(policy):
        return cli_session.fail(f"session not started: client policy {cli_session.codes(policy)}")
    profile, model = args.profile, args.model or ""
    if profile == "governed":
        model, reason = model_picker.codex_model(policy.body, state.config(), model)
        if reason:
            return cli_session.fail(f"session not started: {reason} (use --model with a Workspace Codex alias)")
    if profile == "seat":
        from .codex_seat import logged_in  # noqa: PLC0415

        if not logged_in(codex, state.root):
            return cli_session.fail("needs_configuration: codex_seat_not_logged_in (run: octryx codex login)")
    credential, refused = cli_session.register(state, context, profile, engine="codex")
    if refused:
        return cli_session.fail(f"session not started: {refused}")
    with contextlib.ExitStack() as startup:
        startup.callback(codex_lifecycle.finalize, state, context)
        env = launch.build_child_env(
            os.environ, model={}, state_root=state.root,
            claude_config_dir=state.claude_config_dir_for(launch_process.PROFILE_GOVERNED),
            base_url=base_url, session_key=session_key, workspace_id=workspace_id, work_item=work_item, profile=profile,
            shim=SHIM)
        if refused := workspace_prep.prepare_terminal(state, context, os.getcwd(), env):
            return cli_session.fail(f"session not started: {refused}")
        prepared = _prepared(args, state, context, env, credential, model)
        startup.pop_all()  # governed_runtime owns the session from here
        return codex, context, prepared, label


def _prepared(args: argparse.Namespace, state: LocalState, context: SessionContext, env: dict[str, str],
              credential: str, model: str) -> SimpleNamespace:
    profile, session_key = args.profile, context.session_key
    folder = state.session_dir(session_key)
    folder.mkdir(parents=True, exist_ok=True)
    return SimpleNamespace(
        session_key=session_key, model=model, profile=profile, settings_path=folder / "settings.json", env=env,
        extra={**({"codex_seat": True, "seat_credential": credential, "state_root": str(state.root)}
                  if profile == "seat" else {}),
               "gateway": {"base_url": context.base_url, "session_key": session_key,
                           "workspace_id": context.workspace_id, "workflow_run": ""}, "hook_shim": str(SHIM)})


class SessionNotStartedError(Exception):
    pass


@contextlib.contextmanager
def governed_runtime(state: LocalState, context: SessionContext) -> Iterator[codex_lifecycle.Outcome]:
    with codex_lifecycle.lifetime(state, context) as outcome, _signed(state, context):
        yield outcome


@contextlib.contextmanager
def _signed(state: LocalState, context: SessionContext) -> Iterator[None]:
    hook_key = signer.new_hook_key()  # in this process only: never in a file, env var, argv or log
    with httpx.Client() as http:
        keyed = call_control_plane(state, context, "POST", "/sessions/hook-key", http=http, timeout=15.0,
                                   body={"hook_key": signer.encode_hook_key(hook_key), "state_root": str(state.root)})
    if keyed.outcome != "ok" or keyed.state != "registered":
        raise SessionNotStartedError(f"session not started: hook key {cli_session.codes(keyed)}")
    try:
        hook_signer = signer.start_signer(state, context.session_key, hook_key)
    except signer.SignerUnavailableError as exc:
        raise SessionNotStartedError(f"session not started: hook signer {exc.code}") from exc
    with hook_signer:
        yield


def _run_session(state: LocalState, codex: str, context: SessionContext, prepared: SimpleNamespace, label: str,
                 codex_args: Sequence[str]) -> int:
    session_key, profile, model, base_url = context.session_key, prepared.profile, prepared.model, context.base_url
    try:
        with governed_runtime(state, context) as outcome:
            outcome.reason = "process_error"
            shown = f"{profile}{' (your ChatGPT login)' if profile == 'seat' else ''}"
            sys.stderr.write(f"octryx: session {session_key} | engine Codex | profile {shown}"
                             f" | model {model or 'Codex default'} | workspace {label} | {base_url}\n")
            sys.stderr.flush()
            home = codex_driver.prepare_home(prepared, sandboxed=True, interactive=True)
            if prepared.extra.get("knowledge_only"):
                codex_trust.untrust_folders(home / "config.toml", codex_trust.repository_folders(os.getcwd()))
                if not codex_trust.guard_runs(codex_config.guard_command(str(home / codex_config.ENV_WRAPPER))):
                    return cli_session.fail("session not started: codex_hook_guard_unavailable")
                with httpx.Client() as http:
                    if reason := codex_mcp.knowledge_refusal(state, context, http):
                        return cli_session.fail(f"session not started: codex_platform_tools_unavailable: {reason}")
            try:
                code = supervisor.supervise([codex, "--dangerously-bypass-hook-trust", *codex_args],
                                            codex_driver.environment(prepared, home))
                return outcome.exited(code)
            except OSError:
                return cli_session.fail("session not started: codex_not_startable")
            finally:
                answer_quality.finish(state.session_dir(session_key))
    except SessionNotStartedError as exc:
        return cli_session.fail(str(exc))


__all__ = ["SessionNotStartedError", "governed_runtime", "open_session", "parser", "refused_arg", "run"]
