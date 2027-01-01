# Octryx AI Helm chart

Start from `../values.example.yaml`: it lists only what an installation has to decide. Every other value has a
working default in `values.yaml`.

## Image

No image is published. Build the API image and push it to a registry your cluster can pull from:

```sh
docker build --target api -t <registry>/octryx-api:<tag> .
docker push <registry>/octryx-api:<tag>
```

Then set `images.api.repository` and `images.api.tag` (or a `digest`). The chart refuses to render without
`images.api.repository`.

## Install

```sh
helm install octryx deployment/helm/octryx -n octryx -f my-values.yaml
```

`ingress.maxBodySize` (default `513m`) is the largest request body the ingress forwards, set as the ingress-nginx
annotation `proxy-body-size`. With another controller, set its equivalent in `ingress.annotations`.

## On-demand document conversion

Document conversion is disabled by default. Configure the object store and set `parser.enabled=true` for the
sidecar. On clusters without KEDA, leave `parser.onDemand.enabled=false`. For an isolated worker, install KEDA with its
PostgreSQL scaler, configure the Knowledge object store, then set both `parser.enabled` and `parser.onDemand.enabled`
to `true`. Set `parser.onDemand.scalerSecret` to an existing Secret in this namespace. Its `connection` key must
contain a PostgreSQL connection string for the same database as the API. Use a dedicated login with database CONNECT,
schema USAGE, and access to the aggregate below. Keep
credentials out of values files. Use TLS for external database connections.

After database migrations and before enabling or upgrading the scaler, run
[`templates/_parse-demand.sql.tpl`](templates/_parse-demand.sql.tpl) as the table owner in the application database. The chart packages this SQL file as a
partial. Pass it directly to `psql -v ON_ERROR_STOP=1 -f` using the configured database connection.
For a fresh install, migrate with on-demand conversion disabled first. Replace `metric_reader` with the dedicated
login and verify the query as that login.

```sql
GRANT SELECT (demand) ON public.octryx_parse_demand TO metric_reader;
SELECT demand FROM public.octryx_parse_demand;
```

The view uses its owner's table permissions. The scaler needs no access to task IDs, timestamps or documents.
Once the new scaler is Ready, revoke any former column grants on the outbox. To roll back, restore those grants
on `operation` and `state` before restoring the previous chart. Remove the view before dropping its base tables.

Allow the KEDA operator to reach PostgreSQL. The parse worker needs PostgreSQL, object storage and its workload
identity endpoint. The parser exposes no network service and shares a Unix socket with the worker. The API keeps
its embedding model and index worker. A conversion can cold-start a new node. Use `parser.onDemand.nodeSelector`,
`tolerations` and `podAnnotations` under the same key to control placement and protect active work from voluntary
consolidation. Size `resources.parser` for the largest file and set `extraEnv.OCTRYX_KNOWLEDGE_MAX_PARSE_WAIT_MINUTES`
for the longest expected conversion.

A due parse revision, a claim or a pending conversion with a saved task keeps one worker active.
Future retries without a task do not start a worker. KEDA checks every 10 seconds and owns replica counts after
installation. Monitor scaler errors and the Ready condition separately from idle demand. After 60 idle seconds KEDA can
stop it. A lost sandbox task is retried from the original document on the next attempt. Completed pages in a lost
task must be recomputed. Inspect the ScaledObject conditions and the Knowledge revision before repeating an upload.
Before switching modes, drain active conversions and upgrade both worker and API images together.

The parse pod's `wait-for-schema` init container waits until the database is at the image's own migration head. The
worker repeats that check before every job and holds a shared lock during it. A migration waits for the running job
step, and an older worker claims nothing on a newer schema. A pod that stays in `Init` runs another version than the
API or cannot reach PostgreSQL; its log names the reason.

Check the external metric independently of pod count. Run the following in the monitoring environment with
`namespace` and `scaler` set to the namespace and ScaledObject name. Alert on a failed check. A value of zero
is a valid measurement. The monitoring identity needs read access to the ScaledObject and its external metric.

```bash
set -euo pipefail
metric=$(kubectl -n "$namespace" get scaledobject "$scaler" -o json |
  jq -er 'select(any(.status.conditions[]; .type == "Ready" and .status == "True")) |
          .status.externalMetricNames[0]')
kubectl get --raw "/apis/external.metrics.k8s.io/v1beta1/namespaces/$namespace/$metric?labelSelector=scaledobject.keda.sh%2Fname%3D$scaler" |
  jq -er --arg metric "$metric" '.items[] | select(.metricName == $metric) | .value'
```

## Server runners

`runners.enabled: true` runs the platform's server runners (`docker/runner`) next to the api: Codex sessions in pods
of their own, for chat turns and workflow steps "on the Server runners".

- Build and push the runner image (`docker build -f docker/runner/Dockerfile -t <registry>/octryx-runner:<tag> .`)
  and set `images.runner.repository` and `tag`.
- Add `RUNNER_JOIN_SECRET` (any long random value) to `existingSecret`. The api reads it, and each runner pod gets
  only that key as a file.
- The runner pods reach the platform only through `<release>-octryx-runner-gateway`, a small nginx that forwards to
  the api's port. With `runners.networkPolicy.enabled` (the default), a runner's egress is that gateway and the
  cluster DNS, and nothing reaches a runner. Your CNI must enforce NetworkPolicy; check that it does.
- Set `runners.splitNonRoot=true` on clusters enforcing restricted pod security. Rebuild the runner from this release.
  The launcher and agent communicate over a local Unix socket with peer UID checks. Only the launcher mounts
  the join secret. Set `model.bundledGateway=false` if administrators have configured a separate model gateway.
  This also removes the bundled gateway container, which requires root.
- In the default single-container runner mode the runner starts as root, without any capability but CHOWN, FOWNER, FSETID, SETUID and SETGID. It uses
  them only to hand its writable places to the launcher and to the agent's account (`docker/runner/entry.sh`). The
  namespace therefore needs the Pod Security level `baseline`, not `restricted`.
- `runners.runtimeClassName` sets the pods' RuntimeClass, for example gVisor (`docker/runner/README.md`, "Container
  runtime"). The api admits only runners on that runtime; a missing class means no runner pod starts, and a pool
  turn answers `needs_configuration`.
- A runner's state (its device credential) lives in memory and goes with its pod: a new pod enrolls as a new device.

## Repository indexing and optional offline reranking

Remote Git connectors default to 512 KiB per file. Raise `max_file_bytes` per connector up to 8 MiB when needed.
The path, secret, binary and archive checks still apply. Files above 2 MiB use bounded text windows with line
citations and no symbol analysis. Allow time for both full-text projection and embedding after a sync.
The repository slug is added to the configured product keys when space is available. A completed sync also
reconciles product filters for unchanged revisions. Keep deployment-specific names and glob patterns in the connector.

To enable local reranking, provision the API image with ONNX Runtime, tokenizers and NumPy. Use an AVX2-capable
CPU. Stage the following files from `cross-encoder/ms-marco-MiniLM-L-6-v2` at revision
`233902d25c440f23af6f7d6e94d2946bac0bee0a` in a directory readable by the API on its persistent volume.

| Upstream file | Installed name |
| --- | --- |
| `onnx/model_quint8_avx2.onnx` | `model_quantized.onnx` |
| `tokenizer.json` | `tokenizer.json` |

Set both chart values and restart the API.

```yaml
extraEnv:
  OCTRYX_KNOWLEDGE_RERANKER: local_minilm_v2
  OCTRYX_KNOWLEDGE_RERANKER_DIR: /app/data/models/local_minilm_v2
```

The API verifies the hashes before loading the files. It never downloads model artifacts. Workspace policy
still applies. Check `mode_states.rerank` on a search with multiple hits. If reranking is unavailable the
hybrid results remain usable. The model scores up to 24 candidates per request on a single CPU thread.
Evaluate relevance on representative queries in your own languages before enabling it broadly.

## Model provider egress

Every model call goes through the api's gateway; runners and devices never reach a provider. If the cluster restricts
egress, allow HTTPS (443) from the api pod to `api.anthropic.com` (Claude seat) and `chatgpt.com` (Codex seat), and
from the LiteLLM pod to the providers the Workspaces use (for example `bedrock-runtime.<region>.amazonaws.com`,
`api.openai.com`). Embeddings and rerank (Bedrock) and speech (OpenAI, ElevenLabs, AWS, Azure) are called by the api
directly, not through the gateway. A blocked seat route makes the run wait with `needs_configuration`
(`seat_upstream_unreachable`) instead of timing out.

## Resource names and the database volume

Resource names follow `<release>-octryx` (or `fullnameOverride`), and the internal database is called `octryx`
(or `database.name`). An upgrade keeps its resources and its database volume only under the names they already use:

- `fullnameOverride`: the resource prefix of the existing `<prefix>-postgres` StatefulSet. A different prefix makes
  Helm create a new StatefulSet with a new, empty volume.
- `database.name`: the database name in that volume.

## Packaging the chart

Both containment checks run first, from the repository root, and are not optional: `helm package` archives the
chart directory as it is on disk, including untracked and ignored files, so a package that skips them can leak secret
material. A non-zero exit means: do not package.

```bash
python3 scripts/check_release_values_secrets.py
python3 scripts/check_chart_package_inputs.py deployment/helm/octryx

cd deployment/helm
helm package octryx/
# optional, only to a registry you control:
# helm push octryx-*.tgz oci://<registry>/helm-charts
```

`scripts/local-build-push.sh` does the same for all images and the chart (both checks first) and pushes them to your
own registry; it needs `OCTRYX_REGISTRY`, `OCTRYX_IMAGE_BASE`, `OCTRYX_HELM_OCI_REPO` and `OCTRYX_REGISTRY_USER`
(optional `OCTRYX_REGISTRY_TOKEN`) and has no defaults.

### Keeping one runner identity across pod replacements

For a single split runner, provision a dedicated encrypted ReadWriteOnce or ReadWriteOncePod claim in
the release namespace. Set `runners.splitNonRoot=true`, `runners.replicas=1` and
`runners.identityClaim` to the claim name. The launcher must be able to write as UID 10001 with group
10002. Only the launcher mounts the claim. Its registration, signing key and rotating grant survive pod
replacement. Sessions, checkout files and temporary state remain ephemeral. Without the claim each new
pod enrolls independently. Never share a claim across runners or installations.

Drain active jobs before enabling the claim or updating the runner. The first start with an empty claim
enrolls once. Recreate stops the previous pod before the next starts. A second writer, incomplete identity
or different gateway URL prevents startup. Inspect the mount and registration before recovery. For a lost
or compromised volume revoke the old device, then enroll with a new empty claim. Do not restore a stale
refresh token. The externally managed claim survives uninstall. Restrict pod creation and volume access
in its namespace, then remove the claim according to your credential retention policy.

When converting an existing RollingUpdate deployment with server-side apply, first drain the runner.
Kubernetes can retain the default rollingUpdate fields even if the chart sets them to null. Use a merge
patch on the runner deployment before the Helm upgrade. Check the namespace and deployment name first.
This changes the strategy without changing the pod template.

```sh
kubectl -n "$namespace" patch deployment "$runner_deployment" --type=merge \
  -p '{"spec":{"strategy":{"type":"Recreate","rollingUpdate":null}}}'
```

After the upgrade, verify a connected launcher, then replace its idle pod and check that the same device
reconnects without creating a registration. If abandoning the migration before the upgrade, restore the
previous deployment strategy.
