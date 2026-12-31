"""Exclusive launcher identity on an optional private volume. Never persist the agent workspace."""

import fcntl
import os
from contextlib import contextmanager

from . import device_state
from .state import CREDENTIAL_SET_DEVICE, LocalState


class IdentityError(RuntimeError):
    pass


@contextmanager
def hold_identity(state: LocalState, url: str):
    root = state.identity_root
    if root == state.root:
        yield
        return
    if not root.is_absolute() or not root.is_dir() or root.is_symlink() or root.resolve().is_relative_to(state.root):
        raise IdentityError("runner_identity_mount_invalid")
    fd = os.open(root / "launcher.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise IdentityError("runner_identity_in_use") from exc
        grant = state.with_credential_set(CREDENTIAL_SET_DEVICE)
        paths = [device_state.device_path(state), grant.credentials_path, root / device_state.KEY_FILE]
        if any(p.exists() or p.is_symlink() for p in paths):
            if not all(p.is_file() and not p.is_symlink() for p in paths):
                raise IdentityError("runner_identity_incomplete")
            device, credentials = device_state.load_device(state), grant.credentials()
            if not (device.get("runner") and device.get("device_id") and device_state.existing_public_key(state)
                    and credentials.get("refresh_token") and credentials.get("client_id")
                    and device.get("base_url") == credentials.get("base_url") == url):
                raise IdentityError("runner_identity_invalid")
        yield
    finally:
        os.close(fd)
