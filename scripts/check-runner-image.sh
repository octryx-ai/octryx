#!/usr/bin/env bash
# Exercise the image without enrollment, a workspace mount, credentials or any network.
set -euo pipefail
image=${1:?Usage: scripts/check-runner-image.sh LOCAL_IMAGE}
root=$(cd "$(dirname "$0")/.." && pwd)
parity="$root/scripts/runner_source_parity.py"

# Runs the Python program on standard input inside the image.
image_python() {
    docker run --pull=never --rm -i --read-only --tmpfs /tmp:mode=1777 --network=none --cap-drop=ALL --user=10001:10002 \
        --env OCTRYX_AGENT_UID=10002 --env OCTRYX_SPLIT_RUNNER=1 \
        --entrypoint /opt/octryx/venv/bin/python "$image" -I - "$@"
}

# The checkout manifest is TOML. Some hosts still ship an older system Python.
host_python=python3
if [[ -x "$root/backend/.venv/bin/python" ]]; then
    host_python="$root/backend/.venv/bin/python"
elif command -v python3.12 >/dev/null; then
    host_python=python3.12
fi
"$host_python" -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Runner check needs Python 3.11 or newer")'
inventory=$(image_python inventory / <"$parity")
printf '%s\n' "$inventory" | "$host_python" -I "$parity" compare "$root"

image_python <<'PY'
import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, "/opt/octryx/lib")
from octryx_claude import runner

for module in ("octryx_code_intelligence", "octryx_knowledge", "octryx_workflow",
               "octryx_claude.codex_driver", "octryx_claude.entry",
               "octryx_claude._platform_scripts.transcript_secrets"):
    importlib.import_module(module)

command = runner.agent_command()
assert command == [sys.executable, "-I", "/opt/split/runner.py", "child"], command
assert Path(command[2]).is_file() and os.access(command[2], os.R_OK)
assert os.access("/opt/octryx/entry.sh", os.X_OK)
assert os.access("/opt/octryx/venv/bin/octryx-impact", os.X_OK)
assert importlib.util.find_spec("claude_agent_sdk") is None
from playwright.sync_api import sync_playwright

assert not Path("/usr/bin/Xvfb").exists()
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    try:
        page = browser.new_page()
        page.set_content("<title>Offline check</title>")
        assert page.title() == "Offline check"
    finally:
        browser.close()
print("Headless Chromium verified without a virtual display")
print("Runner launcher, redaction helpers, SDKs and split command verified")
PY
