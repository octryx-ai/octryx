# From a work item to runtime evidence

Use the workspace code graph route `GET /api/v1/workspaces/{workspace_id}/repositories/code-graph/work-item-changes`
with a `work_item_key` and repeated `repository_ids`. Select both the source and deployment repositories.
Interactive users need Work access and permission to read all selected repositories. For MCP, use
`code_graph_summary` with `project_id`, `work_item_key` and an array of `repository_ids` instead of
`repository`. External grants need Work management scope in addition to graph access. A verified server
turn may use its existing read and knowledge:read scopes in that turn's workspace only. This does
not grant the runner permission to manage Work.

The service checks exact ticket references in the published snapshots. A compact or similar ticket
number in an image tag is not an exact reference. Only files admitted to the current snapshot have
lineage. A missing match may reflect an incomplete history, a renamed file, an unselected repository,
or an unmatched revision. Never interpret it as proof that a change was not deployed.

## Operator collection

Install the SDK's `delivery` extra on a trusted operator host with Git, kubectl and complete local
mirrors. The optional adapter reads a single-source Argo CD Application targeting its own cluster,
a namespace's Jobs, and pods belonging to the selected Job. Give the collector only get access to
the configured Application and list access to Jobs and pods in the target namespace. The API
does not need credentials for the target cluster. The collector does not apply manifests or run code
from either repository.

Supply a trusted JSON configuration outside the checkout. Use these fields.

| Fields | Meaning |
| --- | --- |
| workspace_id, source_repository, deployment_repository | Octryx IDs for the workspace and two distinct repositories |
| source_revision | Full published source SHA, refreshed with each source snapshot |
| environment, component | Public labels suitable for all authorized readers |
| context, argo_namespace, application, namespace | Kubernetes context, controller namespace, Application name and target namespace |
| manifest | Relative Application YAML path in the deployment mirror |
| parameter, digest_parameter, version_parameter | Exact Helm parameter names for the source tag, SHA-256 digest and version |
| job_prefix, container, image_repository | Job name prefix before the version, container name and exact image repository without tag |

Run after repository publication and after delivery events, and refresh within 15 minutes to retain
a current observation. The following commands produce a JSON array and atomically replace a
workspace's observation set. Run the second command in the configured Octryx backend environment
with the same persistent storage as the API. For several targets combine the arrays first. A failed
collection must never be published as an empty set. Use a trusted operator channel, never a chat
attachment or a file inside a repository.

```sh
python -c 'import sys, yaml; from octryx_code_intelligence.delivery_git import main; main(sys.argv[1:], yaml.safe_load)' \
    "$CONFIG" "$SOURCE_MIRROR" "$DEPLOYMENT_MIRROR" > "$TEMPFILE" &&
python -m app.services.code_intelligence.delivery_trace "$WORKSPACE_ID" < "$TEMPFILE"
```

The SDK imports no YAML parser. The command passes PyYAML's safe loader from the `delivery` extra.
Another loader works if it is safe for untrusted text. Running the module with `python -m` prints
this requirement and exits with an error.

The collector reads the controller's compared revision and requires matching manifest parameters
in Git. It checks the last 100 first-parent changes at that path. A unique source SHA token must
resolve to a commit reachable from the published source revision. Correlation uses exact commits,
not ancestry inclusion or artifact signatures. An operator is responsible for mapping the correct
mirrors, application and workload. Runtime evidence is as trustworthy as this operator channel.

## Interpreting the result

- `delivery_status` distinguishes absent direct commits, missing observations, revision mismatch,
  historical data and available evidence. Re-indexing to another SHA requires a new collection.
- `manifest_changes` links ticket commits to observed manifest revisions. A value may have been
  carried forward from an earlier revision. The Argo comparison revision is not proof of a sync.
- `job_digest` comes from the Job template. `runtime_digest` comes from a successful owned pod's
  container image ID and zero exit code. An absent, failed or pending run cannot prove execution.
  Registry index and platform image digests can differ. Inspect provenance before inferring why.
- `ambiguous` means the runtime digest appears alongside more than one source reference.
  `manifest_correlated` is an association, not proof of the build inputs. `not_exact_commit` says
  nothing about whether a later build contains an earlier change.
- `stale` observations are historical only. Always present the observation time, job completion
  time and controller sync status separately. A successful batch job proves neither ongoing
  service health nor its business effect. Check an independent postcondition for that.

## Continuous observation and verification

Publish the Git snapshot first. Configure one watch per workspace, source repository,
deployment repository, environment and component. Only trusted operators may install
snapshots, policies or samples. Never expose the installer to a chat tool. Use the API's
storage and service identity for installation. Keep collector configuration, receipts and
keys outside the repository.

From the configured backend directory, run
`python -m scripts.install_delivery_policy "$WORKSPACE_ID" < "$POLICY_FILE"`.
The installer prints the watch key. The JSON policy contains:

- `scope` with exactly `workspace_id`, `source_repository`, `deployment_repository`,
  `environment` and `component` from the published snapshot.
- `channel: "kubernetes"`, `source_tag`, `image_repository` (no tag), and
  `change_commit` (a full commit referenced by the manifest and the requested ticket).
- `binding` with the observed `job_uid`, `runtime_digest` and `completed_at`.
  Rebind only after verifying the new job. A previous job's evidence cannot be reused.
- Optional `build` from CI's `app.services.code_intelligence.delivery_build.sign_build`
  with the exact image repository, runtime digest, source repository ID and full commit.
  Pin the trusted Ed25519 PEM `public_key` independently. Keep the private key in CI.
  Missing or mismatched signatures leave the build unverified.
- For jobs that fetch code at runtime, supply `execution` from the SDK receipt parser
  after matching the successful pod to the bound job. A reported checkout is separate
  from the image build. Do not retain raw logs in the policy.
- `checks` entries contain a unique `id`, `change_commit` and `kind`. For `outcome`
  set numeric inclusive `min` and `max` and a `unit`. Supply an independent measurement
  in `samples` with the same ID, commit, binding, unit, numeric `value` and aware ISO
  `observed_at`. Refresh through a trusted measurement producer. The observer never
  generates business measurements. Samples must follow job completion and be at most
  15 minutes old. At least one outcome and all declared checks must pass.
- For an optional `index` check, pass `--index-check "$CHECK_FILE"` with JSON keys
  `id`, `database` and `expected` (schema, table, index, ordered columns and opclasses).
  Inject OCTRYX_PROBE_DSN through a separate read-only operator environment. Confirm
  the database target independently. A catalog match alone cannot establish an outcome.

Install `deployment/helm/delivery-watch` in the API namespace with a unique Helm
release, the printed `watchKey`, digest-pinned `image`, API service account
`apiAccount` and a `collector` mapping. Set context, namespace, argo_namespace,
application, parameter, digest_parameter, version_parameter, job_prefix, container and
image_repository. Review namespace-wide Job and Pod list permissions before enabling.
No database or signing credentials belong in Helm values. Check scheduled Job completion
and the ticket's observation timestamp. The default interval is five minutes with 24
retained observations. An unavailable or stale channel cannot verify a current outcome.

Without automatic refresh, on controller revision, source tag or desired image drift, refresh the selected Git
indexes, rerun the snapshot collector with verified Git mirrors and republish the full
workspace snapshot. Wait for a newer watch sample. Never relabel the old snapshot.
Removing the Helm release stops collection. Remove the matching operator policy only
when intentionally reverting to snapshot-only reads.

## Multiple targets

Read `delivery_status` alongside the individual traces. A current trace plus a stale
trace, unavailable watch, changed snapshot or mismatched revision gives `partial`.
If only stale traces remain, the status is `historical`. A matching ticket with only
revision mismatches gives `revision_mismatch` and no runtime details. Only links to
the ticket's exact source commits and manifests admitted to the selected deployment
graph participate. An `available` trace still requires separate checks for artifact
identity and effect.

## Automatic refresh after indexing

For immutable Knowledge snapshots, add a `refresh` object to the watch policy with the
same `application`, `namespace`, `argo_namespace`, `parameter`, `version_parameter` and
`digest_parameter` as the collector. Keep the indexed deployment manifest in scope.
On each authorized read the API checks the published graph's file hash, logical target,
controller revision, source tag, version and digest. It derives the current reference
without updating the workspace snapshot or writing to another target. A rollback goes
through the same checks. A missing, stale or excluded file cannot supply current evidence.

A changed revision needs a signed build record for the desired digest, a full commit
in the tag or an unchanged, previously resolved tag, version and digest on the same
source revision. The ticket must still name that commit in the published graph.
Short hashes alone never establish a new link. If no unambiguous reference exists,
collect a fresh full mirror snapshot. Derived traces set `refreshed` and
`history_incomplete`. They do not reconstruct older runtime links from the new manifest.

## Producer integration

Run these commands on a trusted Linux operator worker with the same storage as the
API. Restrict write access to the adapter. Never mount the policy directory or database
credentials into a repository build. The workspace API and agent tools remain read-only.

1. After the image is pushed, sign the immutable digest in trusted CI. The key is an
   unencrypted Ed25519 PEM on standard input. Python callers can use `sign_build`.
   Feed the resulting JSON to the operator bridge on each successful build:

   ```sh
   python -m app.services.code_intelligence.delivery_build --image-repository "$IMAGE" \
       --digest "$DIGEST" --source-repository "$SOURCE_ID" --commit "$COMMIT" < "$KEY" > "$RECORD"
   python -m scripts.publish_delivery_evidence "$WATCH_KEY" --digest "$DIGEST" < "$RECORD"
   ```

   The bridge checks the operator-pinned key, image repository, source repository
   and digest. A second signature may replace the same payload after key rotation.
   A different payload for an existing digest is rejected. Reads reverify the signature.
   An unsigned artifact cannot acquire verified build status through a tag.

2. Enable `measurement_feed: true` and declare each outcome's `source` (trusted
   monitor identifier), `unit`, inclusive `min` and `max`, and `window_seconds`
   (1–900 seconds of maximum sample age). The operator authenticates producers
   outside the application. A source label by itself does not authenticate a sender.
   Publish on every monitoring interval, faster than the shortest configured window:

   ```sh
   python -m scripts.publish_delivery_evidence "$WATCH_KEY" --measurements \
       --index-check "$CHECK_FILE" < "$MEASUREMENTS"
   ```

   Supply exactly `scope` and `samples`. Each sample carries its declared source,
   ID, observed_at, change_commit, binding, unit and numeric value. Use one complete
   set per job. Omit the optional catalog flag if the rule does not require a database.
   With that flag, the adapter adds its own read-only index sample for the configured
   binding. Do not also send the index in the feed. The bridge serializes writers,
   refuses duplicate identities and rejects incomplete, older or conflicting replacements.
   A rerun requiring an execution receipt needs a new operator-validated receipt.
   Publish a new policy for a different change. No measurement is inferred from uptime.

## Personal review signals

The interactive companion reads eligible warnings through `GET /api/v1/attention`.
Open approvals take precedence. A focused workspace read is available through
`GET /api/v1/attention/signals?workspace_id=…`. It requires an interactive session.
Neither endpoint sends messages to a connector. Mobile push and gateway pet reads do
not opt into the extra evidence. Cards are computed on read, not queued for delivery.

The companion considers recent chat and workflow workspaces and assigned work.
It checks up to three workspaces, two work items per workspace and three cards per
workspace. The focused endpoint checks up to five work items and twelve cards.
A two-second scheduling budget (twelve seconds for focused reads) stops additional
work between operations. In-flight reads can finish later. These are bounded leads.
An empty queue cannot certify that a workspace has no outstanding issues.

- Assignment and workflow responsibility establish relevance. For owners and admins,
  observed manifests can also nominate tickets from the source repository history.
  A candidate still needs an unambiguous Work item and a permitted graph read.
  Source references are never permissions. Work and knowledge permissions are
  checked again on each read. Very large selections beyond the graph repository
  limit do not receive code signals from a partial selection.
- A closed ticket can require follow-up if its desired artifact lacks a confirmed run.
  A reference to a historical version alone cannot implicate the ticket in a newer
  job failure or rollout difference. Unknown outcomes and failing checks are distinct.
- Recorded graph dependencies can suggest reviewing another repository or a linked
  document. The absence of a linked change is not proof of a defect. The impact
  provider skips the secondary insight pass.
- Reviewer signals cover changed or expired evidence, inconsistent dates, different
  corrections of the same wording and reported gaps. They are prompts to review
  context, not automatic truth judgments. Document checks sample up to twenty
  recent visible revisions and twenty passages per revision.
- Each warning has a review link and a bounded set of evidence references in
  `signal.evidence`. The existing dismissal action hides that evidence for the
  current user for seven days. The timestamp of a poll does not re-arm it.
  Materially changed evidence creates a new key. At most two cards per kind
  qualify, including hidden cards.
