#!/usr/bin/env bash
# One merge check for local development and CI. Missing tools must fail the run.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# != 2 || $1 != --mode || $2 != pr ]]; then
    echo 'Usage: scripts/full-regression.sh --mode pr' >&2
    exit 2
fi

export OCTRYX_GUARD_BASE="${OCTRYX_GUARD_BASE:-${OCTRYX_BASE_SHA:-v0.0.2-alpha}}"
git cat-file -e "$OCTRYX_GUARD_BASE:backend/tests/guards/_deadcode_baseline.py"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
echo '== Repository, locks and secrets =='
git diff --check HEAD
if [[ -n "${OCTRYX_BASE_SHA:-}" ]]; then
    git diff --check "$OCTRYX_BASE_SHA...HEAD"
    gitleaks git --redact --no-banner --config .gitleaks.toml --log-opts="$OCTRYX_BASE_SHA..HEAD"
fi
(cd backend && uv lock --check)
backend/.venv/bin/python scripts/regression_sources.py "$work/source"
gitleaks dir --redact --no-banner --config .gitleaks.toml "$work/source"

echo '== Workflow, Review, Plugins, Connectors, Knowledge and Code Intelligence SDKs: build and test without the backend =='
(
    cd backend
    .venv/bin/python -m ruff check workflow-sdk/src workflow-sdk/tests review-sdk/src review-sdk/tests review-sdk/examples plugins-sdk/src plugins-sdk/tests connector-sdk/src connector-sdk/tests knowledge-sdk/src knowledge-sdk/tests code-intelligence-sdk/src code-intelligence-sdk/tests
    uv export --locked --only-group build --no-emit-project -o "$work/build.txt" >/dev/null
    # Build the exported tree so setuptools cannot leave distribution metadata in the test checkout.
    for package in workflow-sdk review-sdk plugins-sdk connector-sdk knowledge-sdk code-intelligence-sdk; do
        uv build --wheel --build-constraints "$work/build.txt" --require-hashes --out-dir "$work/dist" "$work/source/backend/$package"
    done
    uv build --build-constraints "$work/build.txt" --require-hashes --out-dir "$work/launcher" "$work/source/clients/octryx-claude"
    .venv/bin/python ../scripts/check_launcher_package.py "$work/launcher"/octryx_claude-*.whl
    uv venv --no-project --python .venv/bin/python "$work/sdk"
    uv pip install --python "$work/sdk/bin/python" --no-deps "$work"/dist/*.whl "$work"/launcher/*.whl
    "$work/sdk/bin/python" -I -c 'import octryx_claude, octryx_connectors, octryx_code_intelligence, octryx_knowledge, octryx_plugins, octryx_review, octryx_workflow'
    "$work/sdk/bin/octryx-connector" check
    "$work/sdk/bin/octryx-impact" --help >/dev/null
    # Use the client test dependencies, but import the installed wheel from the isolated SDK environment.
    package_dir=$("$work/sdk/bin/python" -I -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    OCTRYX_CLAUDE_HOME="$work/launcher-home" OCTRYX_CLAUDE_AUTO_UPDATE=0 \
        ../clients/octryx-claude/.venv/bin/python -I -c \
        'import sys; sys.path.insert(0, sys.argv.pop(1)); from octryx_claude.entry import main; sys.exit(main())' \
        "$package_dir" --help >/dev/null
    uv export --locked --only-group review-tests --no-emit-project -o "$work/review-tests.txt" >/dev/null
    uv pip install --python "$work/sdk/bin/python" --require-hashes -r "$work/review-tests.txt"
    # Separate interpreters also collect function-style tests without sharing test modules.
    for package in workflow-sdk review-sdk plugins-sdk connector-sdk knowledge-sdk code-intelligence-sdk; do
        "$work/sdk/bin/python" -I -m pytest -q -c /dev/null -p no:cacheprovider "$work/source/backend/$package/tests"
    done
)

echo '== Provider wheels: empty host, individual, combined and full installs =='
(
    cd backend
    uv pip install --target "$work/build-tools" --require-hashes -r "$work/build.txt"
    PYTHONPATH="$work/build-tools" .venv/bin/python scripts/build_connector_providers.py all --offline --out-dir "$work/providers"
    .venv/bin/python ../scripts/check_wheel_notices.py "$work"/{providers,dist,launcher}/*.whl
    .venv/bin/python scripts/check_provider_matrix.py "$work/providers"
)

echo '== Backend: lint, migrations and all tests including name and structural guards =='
(
    cd backend
    .venv/bin/python -m ruff check app tests
    heads=$(.venv/bin/python -m alembic heads)
    echo "$heads"
    if [[ $(printf '%s\n' "$heads" | awk '/ \(head\)/ { n++ } END { print n+0 }') != 1 ]]; then
        echo 'Expected exactly one Alembic migration head.' >&2
        exit 1
    fi
    .venv/bin/python -m tests.guards.module_boundaries
    .venv/bin/python -m pytest -q tests
)
echo '== Launcher: all tests =='
(cd clients/octryx-claude && .venv/bin/python -m pytest -q tests)

echo '== Web: lint, unit tests, types and production build =='
(
    cd frontend/chat
    npm run lint
    npm test
    npm run providers:check
    node_modules/.bin/tsc --noEmit
    npm run build -- --outDir "$work/web"
)
echo '== Chart and package containment =='
helm lint deployment/helm/octryx -f deployment/helm/values.example.yaml
for split in true false; do
    helm template octryx deployment/helm/octryx -f deployment/helm/values.example.yaml \
        --set runners.enabled=true --set runners.splitNonRoot="$split" \
        --set images.runner.repository=registry.example.test/octryx-runner \
        --show-only templates/runners.yaml >"$work/runner-$split.yaml"
done
backend/.venv/bin/python scripts/check_chart_package_inputs.py deployment/helm/octryx
backend/.venv/bin/python scripts/check_release_values_secrets.py
echo 'All required regression steps passed.'
