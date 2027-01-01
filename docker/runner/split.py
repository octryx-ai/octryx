"""Run launcher and Codex as separate non-root containers. Forward only the child process streams."""

import json
import os
import sys
import socket
import struct
import subprocess
import signal
import shutil
from pathlib import Path
import threading
import contextlib
import time

sock = "/run/agent/child.sock"


def peer(s, uid):
    if (
        struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
        != uid
    ):
        raise PermissionError()


def handle(s):
    with s:
        peer(s, 10001)
        data, fds, flags, _ = socket.recv_fds(s, 131072, 3)
        try:
            if len(fds) != 3 or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
                return
            argv, cwd, env = json.loads(data)
            p = subprocess.Popen(
                argv,
                env=env,
                cwd=cwd,
                stdin=fds[0],
                stdout=fds[1],
                stderr=fds[2],
                start_new_session=True,
            )
        finally:
            for fd in fds:
                os.close(fd)
        s.settimeout(0.25)
        try:
            while p.poll() is None:
                try:
                    if not s.recv(1):
                        break
                except socket.timeout:
                    pass
            if p.returncode is not None:
                s.send(str(p.returncode).encode())
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()


def clean_scratch(root, *, shared=False):
    keep = {"agent-home", "home"} if shared else {"agent-home"}
    # The agent home is a nested mount cleaned separately by the launcher.
    for entry in root.iterdir():
        if entry.name in keep:
            continue
        if entry.is_symlink() or not entry.is_dir():
            entry.unlink()
        else:
            shutil.rmtree(entry)
    return int(any(entry.name not in keep for entry in root.iterdir()))


def main():
    os.umask(0o007)
    if sys.argv[1] in ("clean", "clean-shared"):
        mounts = {line.split()[4] for line in Path("/proc/self/mountinfo").read_text().splitlines()}
        shared = sys.argv[1] == "clean-shared"
        required = {"/tmp"} if shared else {"/tmp", "/tmp/agent-home"}
        if os.getuid() != 10002 or not required <= mounts:
            raise PermissionError()
        return clean_scratch(Path("/tmp"), shared=shared)
    if sys.argv[1] == "agent":
        if os.getuid() != 10002:
            raise PermissionError()
        with contextlib.suppress(FileNotFoundError):
            os.unlink(sock)
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            server.bind(sock)
            os.chmod(sock, 0o660)
            server.listen(12)
            while True:
                conn, _ = server.accept()
                threading.Thread(target=handle, args=(conn,), daemon=True).start()
    if sys.argv[1] == "child":
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
            s.connect(sock)
            peer(s, 10002)
            socket.send_fds(
                s,
                [json.dumps([sys.argv[2:], os.getcwd(), dict(os.environ)]).encode()],
                [0, 1, 2],
            )
            return int(s.recv(32) or b"125") % 256
    if sys.argv[1] != "launcher" or os.getuid() != 10001:
        raise PermissionError()
    os.makedirs("/tmp/home", mode=0o700, exist_ok=True)
    sys.path.insert(0, "/opt/octryx/lib")
    from octryx_claude import runner

    # The image entrypoint must enforce the same isolation as a chart-launched process.
    os.environ.update(OCTRYX_AGENT_UID="10002", OCTRYX_SPLIT_RUNNER="1", OCTRYX_SHARED_STATE="1")
    for _ in range(120):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
                channel.settimeout(1)
                channel.connect(sock)
                peer(channel, 10002)
            break
        except (FileNotFoundError, ConnectionRefusedError):
            time.sleep(0.5)
    else:
        raise SystemExit("Runner agent unavailable")
    return runner.main()


if __name__ == "__main__":
    sys.exit(main())
