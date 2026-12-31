#!/usr/bin/env bash
# Probe a disposable local container. Keep the image entrypoint, init and agent switch.
set -euo pipefail
image=${1:?Pass a locally built runner image}
id=$(docker image inspect --format '{{.Id}}' "$image")
probe=$(mktemp "$(cd "$(dirname "$0")" && pwd -P)/.identity.XXXXXXXX")
container=
cleanup() {
    if [[ -n "$container" ]]; then docker rm -fv "$container" >/dev/null; fi
    rm -- "$probe"
}
trap cleanup EXIT
cat >"$probe" <<'PY'
from pathlib import Path
import subprocess
import sys

from octryx_claude.runner import agent_command


def main():
    for proc in ("1", "self"):
        status = dict(line.split(":", 1) for line in Path(f"/proc/{proc}/status").read_text().splitlines())
        assert set(status["Uid"].split()) == {"10001"}
        assert set(status["Gid"].split()) == {"10001"}
        assert status["NoNewPrivs"].strip() == "1"
        for cap in ("CapPrm", "CapEff", "CapInh", "CapAmb"):
            assert int(status[cap], 16) == 0xc0, cap  # only SETUID and SETGID
    private = Path("/tmp/home/private")
    private.write_text("local probe")
    subprocess.run(agent_command() + [sys.executable, "-I", "-c", """
import os
from pathlib import Path
assert os.getresuid() == (10002,) * 3 and os.getresgid() == (10002,) * 3
assert not os.getgroups()
status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
assert status["NoNewPrivs"].strip() == "1"
for cap in ("CapPrm", "CapEff", "CapInh", "CapAmb"):
    assert int(status[cap], 16) == 0, cap
assert not os.access("/tmp/home/private", os.R_OK)
assert not os.access("/opt/octryx/entry.sh", os.W_OK)
Path("/workspace/agent-output").write_text("ok")
"""], check=True)
    assert Path("/workspace/agent-output").read_text() == "ok"
    print("Runner identity and agent isolation verified")
PY
chmod 644 "$probe"
# Mount only the command handler. No device registration or external network access.
test "$(docker image inspect --format '{{.Config.User}}' "$id")" = "10001:10001"
container=$(docker create --user 0:0 --network none --read-only --cap-drop ALL \
    --mount "type=bind,source=$probe,target=/opt/octryx/lib/octryx_claude/entry.py,readonly" \
    --cap-add CHOWN --cap-add FOWNER --cap-add FSETID --cap-add SETUID --cap-add SETGID \
    --security-opt no-new-privileges:true --tmpfs /tmp:exec,mode=1777 \
    --tmpfs /workspace:exec --tmpfs /var/lib/octryx:exec "$id")
result=$(docker start -a "$container")
printf '%s\n' "$result"
grep -Fxq 'Runner identity and agent isolation verified' <<<"$result"
test "$(docker inspect -f '{{.State.ExitCode}}' "$container")" = 0
