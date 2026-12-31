#!/usr/bin/env bash
# Run from a clean checkout with backend dev dependencies, npm, Gitleaks and Trivy.
# Pass the resolved image references from the installation, including local builds by image ID.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# == 0 )); then
    echo "Provide the image digests of the services under review." >&2
    exit 2
fi
for image in "$@"; do
    if [[ ! $image =~ ^([a-zA-Z0-9][a-zA-Z0-9._:/-]+@)?sha256:[a-f0-9]{64}$ ]]; then
        echo "Each image must be an immutable repository digest or a local image ID." >&2
        exit 2
    fi
done

failed=0
check() {
    if ! "$@"; then
        printf 'Review failed: %s\n' "$1" >&2
        failed=1
    fi
}
python=backend/.venv/bin/python
check "$python" scripts/check_package_sources.py
check "$python" scripts/check_release_values_secrets.py
check gitleaks dir --redact --no-banner --config .gitleaks.toml .
check bash scripts/dependency_audit.sh
for requirements in docker/runner/requirements.txt plugins/mail-inbox/bridge/requirements.txt docker/ner/requirements.txt; do
    check backend/.venv/bin/pip-audit --disable-pip --require-hashes -r "$requirements"
done
for package in frontend/chat docker/runner/browser-mcp; do
    check npm --prefix "$package" audit
done
check trivy fs --scanners vuln,misconfig --severity HIGH,CRITICAL --exit-code 1 .
for image in "$@"; do
    check trivy image --scanners vuln --severity HIGH,CRITICAL --exit-code 1 "$image"
done
exit "$failed"
