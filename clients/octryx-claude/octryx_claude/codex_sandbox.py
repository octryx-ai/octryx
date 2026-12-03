"""Which Codex sandbox and approval policy a turn runs under."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from .codex_hook_input import PLAN_MODE

logger = logging.getLogger(__name__)

# Set by the server runner image: without user namespaces Codex's sandbox cannot start; the container is the boundary.
CONTAINER_BOUNDARY_ENV = "OCTRYX_CODEX_CONTAINER_BOUNDARY"
ASK_BEFORE_CHANGES = "default"  # the chat's permission mode that asks before a change
CONFIG_APPROVAL = "on-request"


def container_boundary(prepared: Any) -> bool:
    return (prepared.env.get(CONTAINER_BOUNDARY_ENV) or os.environ.get(CONTAINER_BOUNDARY_ENV)) == "1"


def read_only_turn(prepared: Any) -> bool:
    return prepared.extra.get("permission_mode") == PLAN_MODE


def restricted_turn(prepared: Any) -> bool:
    return read_only_turn(prepared) or prepared.extra.get("restricted") is True


def sandbox_mode(sandboxed: bool, boundary: bool, read_only: bool) -> str:
    # Behind a container boundary no Codex sandbox starts; a plan turn is then read-only through the hooks alone.
    if boundary:
        return "danger-full-access"
    if read_only:
        return "read-only"
    return "workspace-write" if sandboxed else "danger-full-access"


# A Codex 0.169 permission profile: the sandbox mode plus Claude Code's denyRead on the launcher's state folder.
PERMISSION_PROFILE = "octryx"
_PROFILE_PARENTS = {"workspace-write": ":workspace", "read-only": ":read-only"}
_SANDBOX_TYPE = {"read-only": "readOnly", "workspace-write": "workspaceWrite", "danger-full-access": "dangerFullAccess"}


def blocked_state_root(prepared: Any, sandbox: str) -> str:
    # macOS only: Linux's bubblewrap empties a denied folder whole and keeps no read carve-out inside it, which would
    # take the test-run shim and the launcher's tools with it.
    if sandbox not in _PROFILE_PARENTS or sys.platform != "darwin":
        return ""
    return str(prepared.env.get("OCTRYX_CLAUDE_HOME") or "")


def _variants(path: str) -> list[str]:
    return list(dict.fromkeys([os.path.abspath(path), os.path.realpath(path)]))


def _readable(root: str, wrapper: Path, prepared: Any) -> list[str]:
    # What a sandboxed command still needs from the state folder, none of it a credential: the test-run shim, the
    # launcher it starts, the run contract it reads, the style tools and Codex's shell snapshot (the person's shell
    # setup, filtered by the turn's shell_environment_policy).
    from .local_policy import CONTRACT_FILE  # noqa: PLC0415
    from .tools import tools_root  # noqa: PLC0415

    roots = _variants(root)
    paths = [str(wrapper), sys.prefix, str(Path(__file__).resolve().parents[1]), str(tools_root(Path(root))),
             str(Path(prepared.settings_path).parent / CONTRACT_FILE), str(wrapper.parent / "shell_snapshots")]
    inside = [variant for path in paths for variant in _variants(path)
              if any(variant == top or variant.startswith(top.rstrip("/") + "/") for top in roots)]
    return list(dict.fromkeys(inside))


def permission_profile(prepared: Any, sandboxed: bool, wrapper: Path) -> tuple[str, str]:
    sandbox = sandbox_mode(sandboxed, container_boundary(prepared), read_only_turn(prepared))
    root = blocked_state_root(prepared, sandbox)
    if not root:
        if sandbox in _PROFILE_PARENTS and sys.platform == "darwin":
            logger.warning("OCTRYX_CLAUDE_HOME is not set: Codex's sandbox runs without the read block on the "
                           "launcher's state folder")
        return "", ""
    entries = [*(f"{json.dumps(path)} = \"deny\"" for path in _variants(root)),
               *(f"{json.dumps(path)} = \"read\"" for path in _readable(root, wrapper, prepared))]
    tables = [f"[permissions.{PERMISSION_PROFILE}]", f"extends = {json.dumps(_PROFILE_PARENTS[sandbox])}",
              f"[permissions.{PERMISSION_PROFILE}.filesystem]", *entries]
    return f"default_permissions = {json.dumps(PERMISSION_PROFILE)}\n", "\n" + "\n".join(tables) + "\n"


def thread_permissions(prepared: Any, sandbox: str) -> tuple[dict[str, str], dict[str, str]]:
    # A thread's own sandbox would replace the profile and with it the read block.
    if blocked_state_root(prepared, sandbox):
        return {}, {"default_permissions": PERMISSION_PROFILE}
    return {"sandbox": sandbox}, {}


def thread_took(reply: dict[str, Any], prepared: Any, sandbox: str) -> bool:
    if (reply.get("sandbox") or {}).get("type") != _SANDBOX_TYPE[sandbox]:
        return False
    profile = (reply.get("activePermissionProfile") or {}).get("id")
    return not blocked_state_root(prepared, sandbox) or profile == PERMISSION_PROFILE


def turn_sandbox(prepared: Any) -> str:
    sandboxed = prepared.extra.get("permission_mode") != "bypassPermissions"
    return sandbox_mode(sandboxed, container_boundary(prepared), read_only_turn(prepared))


def thread_approval(prepared: Any) -> str:
    # Behind a container boundary Codex has no sandbox whose refusal would make it ask, so "ask before changes" is
    # Codex's policy of asking before every command not known to be read-only. Per thread only: Codex 0.169 refuses
    # ``untrusted`` in config.toml.
    if container_boundary(prepared) and prepared.extra.get("permission_mode") == ASK_BEFORE_CHANGES:
        return "untrusted"
    return CONFIG_APPROVAL


__all__ = [
    "ASK_BEFORE_CHANGES",
    "CONFIG_APPROVAL",
    "CONTAINER_BOUNDARY_ENV",
    "PERMISSION_PROFILE",
    "blocked_state_root",
    "container_boundary",
    "permission_profile",
    "read_only_turn",
    "restricted_turn",
    "sandbox_mode",
    "thread_approval",
    "thread_permissions",
    "thread_took",
    "turn_sandbox",
]
