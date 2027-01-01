"""Environment boundaries for the Codex process, hook wrapper and tool shells."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .codex_sandbox import read_only_turn, restricted_turn

# Tool shells get none of the launcher's variables and no platform credential (Codex passes the whole environment
# on by default, *TOKEN* included); the few that tools read come back by value (:func:`shell_environment`).
SHELL_ENVIRONMENT = {"inherit": "all", "ignore_default_excludes": False,
                     "exclude": ["OCTRYX_*", "ANTHROPIC_*", "CLAUDE_CODE_*"]}
SHELL_PASSTHROUGH = ("OCTRYX_TURN_MARK", "OCTRYX_BROWSER_CHANNEL", "OCTRYX_BROWSER_MISSING", "OCTRYX_NO_BUILD_CACHE")
# What the hook wrapper may carry: the session's facts, never a credential (the wrapper is a file).
SESSION_METADATA = frozenset({
    "OCTRYX_BASE_URL", "OCTRYX_BROWSER_CHANNEL", "OCTRYX_BROWSER_EXTERNAL", "OCTRYX_BROWSER_MISSING",
    "OCTRYX_CLAUDE_EXECUTABLE", "OCTRYX_CLAUDE_HOME", "OCTRYX_CODEX_CONTAINER_BOUNDARY", "OCTRYX_CODEX_PATH",
    "OCTRYX_CONTEXT_MANAGER", "OCTRYX_CREDENTIAL_SET", "OCTRYX_DEFER_SESSION_END", "OCTRYX_NO_BUILD_CACHE",
    "OCTRYX_PROFILE", "OCTRYX_SANDBOX_BRANCH", "OCTRYX_SANDBOX_RUN_ID", "OCTRYX_SESSION_KEY",
    "OCTRYX_SESSION_MODE", "OCTRYX_TEST_RUN_SHIM", "OCTRYX_TURN_MARK",
    "OCTRYX_WORKFLOW_RUN", "OCTRYX_WORKSPACE", "OCTRYX_WORKSPACE_ID", "OCTRYX_WORK_ITEM", "OCTRYX_TOKEN_SOCKET",
    "OCTRYX_SHARED_STATE"})
LOGIN_CREDENTIALS = ("OCTRYX_USERNAME", "OCTRYX_PASSWORD")


def agent_mode() -> bool:
    from .runner import agent_uid  # noqa: PLC0415

    return agent_uid() is not None


def runner_git(prepared: Any) -> dict[str, str]:
    # Codex filters *KEY* in child shells. Rebuild only the runner's final safe.directory pair.
    if not agent_mode():
        return {}
    env = prepared.env
    count = env.get("GIT_CONFIG_COUNT", "")
    if not count.isdecimal() or len(count) > 6 or not int(count):
        return {}
    index = int(count) - 1
    path = env.get(f"GIT_CONFIG_VALUE_{index}", "")
    if env.get(f"GIT_CONFIG_KEY_{index}") != "safe.directory" or not os.path.isabs(path):
        return {}
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": path}


def hook_env(prepared: Any) -> dict[str, str]:
    from .codex_hook_input import CODEX, ENGINE_ENV, PLAN_MODE, RESTRICTED_MODE, TURN_MODE_ENV  # noqa: PLC0415

    env = {key: value for key, value in prepared.env.items() if key in SESSION_METADATA}
    env.update(runner_git(prepared))
    env[ENGINE_ENV] = CODEX  # the hooks know they answer Codex (no ``ask``)
    if restricted_turn(prepared):
        env[TURN_MODE_ENV] = PLAN_MODE if read_only_turn(prepared) else RESTRICTED_MODE
    return {**env, **agent_env(prepared)}


def agent_env(prepared: Any) -> dict[str, str]:
    # Under an agent account: its own HOME and the launcher's token broker instead of the credential file.
    if not agent_mode():
        return {}
    from .runner import AGENT_HOME, broker_socket  # noqa: PLC0415
    from .state import LocalState  # noqa: PLC0415
    from .token_broker import SOCKET_ENV  # noqa: PLC0415

    root = prepared.env.get("OCTRYX_CLAUDE_HOME") or ""
    return {SOCKET_ENV: str(broker_socket(LocalState(Path(root) if root else None))), "HOME": AGENT_HOME}


def shell_environment(prepared: Any) -> dict[str, Any]:
    kept = {name: prepared.env[name] for name in SHELL_PASSTHROUGH if prepared.env.get(name)}
    kept.update(runner_git(prepared))
    if read_only_turn(prepared):  # no pager a plan turn could steer through stdin past its hooks (``!cmd``)
        kept.update(PAGER="cat", GIT_PAGER="cat")
    return {**SHELL_ENVIRONMENT, **({"set": kept} if kept else {})}


def environment(prepared: Any, home: Path) -> dict[str, str]:
    env = {key: value for key, value in prepared.env.items() if not key.startswith(
        ("ANTHROPIC_", "CLAUDE_CODE_", "GIT_CONFIG_"))}
    env.update(runner_git(prepared))
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL", *LOGIN_CREDENTIALS):
        env.pop(name, None)  # the session's provider is the platform, never a key of the person's shell
    env["CODEX_HOME"] = str(home)
    env.update(agent_env(prepared))
    from .codex_hook_input import CODEX, ENGINE_ENV  # noqa: PLC0415
    from .codex_seat import SEAT_CREDENTIAL_ENV  # noqa: PLC0415

    env[ENGINE_ENV] = CODEX
    credential = str(prepared.extra.get("seat_credential") or "")
    if prepared.extra.get("codex_seat") and credential:
        env[SEAT_CREDENTIAL_ENV] = credential  # the seat route's session credential, in the process env only
    return env
