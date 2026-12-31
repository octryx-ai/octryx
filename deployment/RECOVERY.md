# Install and recover a team instance

## First installation

Use a clean checkout and record the commit, image IDs or digests, platform, PostgreSQL major version and enabled
profiles. Keep the old images and configuration available for recovery. Use a separate deployment directory for
each version. Keep production credentials and backups outside the checkout.

For a fresh local team, run `bash scripts/start-team.sh` from the checkout in a terminal.
It uses the project name `team`. The installer writes its settings with owner-only access.
Only use a trusted checkout and Docker host. Keep `.env` out of version control and support logs.
For existing settings, `bash scripts/start-team.sh --check` validates the provider fields
and port without starting containers or calling a model. The first successful chat verifies access.
The gateway imports the model on first start. Change an existing route in Admin, not by
replacing the original file. If startup stops, inspect `docker compose -p team ps -a` first.
After correcting the cause on a new installation, resume with
`docker compose -p team up -d --build --wait runner`. Preserve existing volumes.
For a different project name or optional profiles, use the manual steps below.

For Docker Compose, copy `.env.example` to `.env`, restrict its permissions and configure **one** model access.
Choose an endpoint reachable from the model gateway. Inside a container, localhost refers to its own network
namespace. Use a dedicated project name and an unused local port. The following commands assume the project
name `team`, the default port and the default deployment file.

```sh
docker compose -p team config -q
docker compose -p team up -d --build --wait runner
docker compose -p team ps -a
docker compose -p team logs api | grep "setup code"
```

Open [setup](http://localhost:8000/chat/setup) locally. Use the one-time code to create the administrator.
Keep the code private. Sign out and sign in again. Create a Workspace, add a reader, verify the model in Admin
and send a question. Confirm the reader sees the Workspace and cannot administer users. Check the gateway,
object store, API and database health and successful exit of secrets-init and migrate. The team installer starts the server runner for chat.
Check its connection in the setup guide before assigning server jobs. Keep the API bound to loopback unless using an authenticated TLS ingress.

For Kubernetes, use the [chart instructions](helm/octryx/README.md) and [example values](helm/values.example.yaml).
Set an immutable image reference, a unique host, a pre-created Secret, persistent storage and an object store.
Use a dedicated namespace. Check the selected cluster and namespace before each operation. Wait for the migration
init container, all configured API pod containers, bound claims and the API health endpoint. Complete the same administrator,
model and Workspace checks. An installation without an object store cannot retain Knowledge originals there.

With the bundled Helm gateway, the API waits for local readiness during startup for up to five minutes.
An outage after startup does not block API health. If the gateway is still down when the wait expires,
check both containers, restore gateway connectivity and restart the API if the initial model is missing.
For a TLS ingress, configure only the actual trusted proxy addresses. For a local port-forward, open the
forwarded URL directly. A request using the public HTTPS origin on a local HTTP connection can be rejected.

### Interrupted PostgreSQL upgrades

Compose waits for the PostgreSQL TCP listener. The temporary server used to initialise a volume only
accepts local socket connections. If a connection drops during `alembic upgrade head`, the migration
opens a new connection, takes the schema lock and reads the current revision again. Keep migrations
transactional and free of external side effects. A lost commit acknowledgement can mean the database
already reached the target revision.

The command allows up to seven retries with 120 seconds of total backoff, plus connection, lock and
execution time. A refused first connection, invalid credentials and schema errors fail immediately.
Other targets, downgrades and SQLite do not use this retry policy. If retries run out, keep writes
blocked, inspect the PostgreSQL logs and check the current revision against the expected head before
following the recovery procedure. Never stamp a failed migration as complete.

## Operator checks

The default Compose project runs the API, model gateway, PostgreSQL and object store. Use the same project name, environment and Compose files on every command. The demo overlay is a separate example with sample data. Use the base file alone for a team.

| Symptom | Check and recovery |
|---|---|
| Compose stops during configuration | Run `docker compose -p team config -q`. Check `LLM_PROVIDER` and `AGENT_DEFAULT_MODEL` in the Compose environment. Use the provider-specific credentials in `.env.example`. Avoid printing the expanded configuration. |
| The service never becomes ready | Inspect `docker compose -p team ps -a`. Check the exit status of secrets-init and migrate before the API. Inspect logs locally and redact setup codes and credentials before sharing. |
| No first-run form | Check the project name, port and database. An initialized database uses `/chat/login`. Never remove volumes to get another code. |
| Chat cannot use a model | Verify the selected model, endpoint reachability from the gateway and provider authorization. API health alone is insufficient. |
| Document conversion unavailable | The base Compose file includes no Docling service. Text and Markdown can be tested without it. For PDF, HTML or Office on Kubernetes, enable the [parser](helm/octryx/README.md#on-demand-document-conversion) and configure object storage. |
| Server execution is unavailable | Verify the [runner](../docker/runner/README.md), its registration, access to the gateway and Workspace policy. Local device sign-in does not register a server runner. |
| Restore refuses a target | Use a new, isolated project name. Inspect partial volumes before retrying. Never reuse or overwrite the source. |

For the default local port, check `curl -fsS http://localhost:8000/api/v1/health`. Then complete the [team checks](TEAM.md) with separate accounts. A Workspace configuration export is not a backup of the instance. Keep the database, encryption material and originals together for recovery.

## Cold backup for the standard Compose volumes

This procedure needs Python 3.9 or newer, Docker access, the stopped database container and its local image.
It copies physical volumes. It does not convert PostgreSQL versions or architectures. Use the same database image
and compatible storage on restore. Back up external stores, mounted plugins, model files and configuration
(including the protected environment file) separately at the same point in time. Record the image IDs for
all services. Keep a trusted, encrypted copy of the resulting directory and manifest outside the host.
The archives contain credentials, session keys and private team data. SHA-256 detects corruption, not tampering.

1. Block new traffic, inbound hooks and scheduled work. Drain active jobs and stop external workers.
2. Stop **all** services, including optional profiles. Keep them stopped throughout the copy. Do not run
   `down` before the backup. Check capacity for an uncompressed copy of every volume.
3. From the checkout root, choose a new private directory outside the checkout.

```sh
docker compose -p team --profile '*' stop -t 120
B="$HOME/team-$(date +%Y%m%d-%H%M%S)"
python3 scripts/compose_snapshot.py backup "$B" --project team
python3 scripts/compose_snapshot.py verify "$B"
```

The snapshot includes the PostgreSQL cluster (application and LiteLLM databases), generated keys and runner
join state, application files, uploads, object store and the optional local model volume when present.
A missing manifest means the backup did not complete. Never start from a partial restore.

## Rehearsal, upgrade and rollback

Restore trusted backups only. Use an isolated host or network with outbound actions blocked, a different
project name and a free port. Keep the source stopped. Do not run two copies with the same identities against
live integrations. Check that the image recorded in the manifest is available and pin it in the restore
configuration. Use the original Compose file and the same database name. Before starting, compare the gateway
and application image IDs against the saved deployment record.

```sh
python3 scripts/compose_snapshot.py restore "$B" --project recovery
OCTRYX_PORT=18000 docker compose -p recovery up -d --no-build --pull never api
docker compose -p recovery ps -a
```

Restore creates new named volumes and leaves them stopped. An existing project or target volume is refused.
On failure, quarantine partial volumes and retry under a new name. Never rename, clear or reuse the original
volumes. Compare the migration revision, row counts and contents, role assignments, password sign-in, decryption
of stored connections, original file checksums and model access. Run a negative rights check as the reader.
Verify that no new setup code was needed. Restart the API and reconnect a device during a resumable job.
Confirm that a late result cannot replace the active turn.

After the rehearsal, stop the recovery project. For the upgrade, use the new checkout, the original project
name and the same protected settings. Build the new images under distinct tags. Start the services and check
the migration exit status, health, model, Workspace and rights again. Keep writes blocked until acceptance.
To roll back, stop the upgraded stack and start a separately restored copy on the old images. Preserve the
newer data and reconcile changes since the backup before switching traffic. Never point old code at a newer schema.

## Kubernetes recovery

Quiesce ingress, jobs and writers. Back up both databases (including owners and grants), Secret material,
persistent claims, external object storage and the exact values and images together. For a physical snapshot,
stop PostgreSQL cleanly first. Use the storage provider's consistent snapshot and restore procedures. The Compose
tool does not handle Kubernetes volumes. Restore into an isolated namespace without ingress, with new claims
and a separate object store. Restore both databases and Secrets before starting the matching chart. Check claim
names, object versions and the same data and access checks as for Compose. A Helm rollback alone cannot restore
a database. Keep the production namespace untouched until the isolated rehearsal passes.

## Remove a deployment

Use `docker compose -p recovery --profile '*' down` to remove containers and networks while retaining data.
Use `helm uninstall` with the explicit release, context and namespace. Inspect retained claims and Secrets.
Delete volumes, claims, external objects and backups only by explicit decision after confirming their ownership.
An empty API endpoint list does not demonstrate isolation of a database. Inspect ingress routes, services,
endpoint slices and applicable network policies before retiring the old instance.
