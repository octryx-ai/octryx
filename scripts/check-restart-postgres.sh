#!/usr/bin/env bash
# Isolate lock and takeover tests from regular tests and any configured database.
set -euo pipefail
cd "$(dirname "$0")/../backend"
export POSTGRES_PASSWORD
POSTGRES_PASSWORD=$(openssl rand -hex 24)
container=$(docker run -d --rm --tmpfs /var/lib/postgresql/data:rw,size=768m \
    -e POSTGRES_PASSWORD -p 127.0.0.1::5432 pgvector/pgvector:pg16@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30)
trap 'docker stop "$container" >/dev/null' EXIT
port=$(docker port "$container" 5432/tcp | cut -d: -f2)
[[ $port =~ ^[0-9]+$ ]] || exit 1
for _ in {1..40}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then
        break
    fi
    sleep 1
done
docker exec "$container" createdb -U postgres restart_test
export DATABASE_URL="postgresql+asyncpg://postgres:$POSTGRES_PASSWORD@127.0.0.1:$port/restart_test"
export OCTRYX_TEST_LEDGER_POSTGRES_URL="$DATABASE_URL"
export JWT_SECRET ENCRYPTION_KEY FORCE_SECURE_AUTH_COOKIES=true
JWT_SECRET=$(openssl rand -hex 32)
ENCRYPTION_KEY=$(openssl rand -hex 16)
.venv/bin/python -m alembic upgrade head
export OCTRYX_TEST_POSTGRES_URL="${DATABASE_URL%/*}/postgres"
export OCTRYX_TEST_REQUIRE_POSTGRES=1
# Keep lock tests serial. Their observers inspect all waiting transactions on this server.
.venv/bin/python -m pytest -q -n0 -rs -m postgres tests
