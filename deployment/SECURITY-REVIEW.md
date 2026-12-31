# Community security review

Use a clean local checkout of the candidate. Keep reports private and leave production credentials unset.
Record the commit, platform, scan database date, enabled profiles and image IDs. Match each running image
to the actual build or repository digest. Include the API, runner, gateways, database, storage, parser and
all enabled plugins. Repeat on each supported architecture. Never treat an old local tag as the candidate.

## Before installation

Run `python3.12 scripts/check_package_sources.py` before dependency installation. Install backend development
tools using `uv sync --frozen --extra dev` from the backend directory. Install frontend dependencies with
`npm ci --ignore-scripts` in `frontend/chat`. Review lock changes together with their manifests. Regenerate
the runner and mail bridge locks from their respective `requirements.in` files using the command in the
lock header. Keep direct model downloads pinned by SHA-256 and verify their upstream origin separately.

## Checks

- Run `scripts/full-regression.sh --mode pr` and the isolated PostgreSQL tests in
  `scripts/check-restart-postgres.sh`. Confirm that both account deactivation and role changes take
  effect for existing sessions and in-flight work. Check browser and API credential precedence, MCP
  grants, workspace membership, worker identity, outbound policy, approvals and secret redaction.
- Run `scripts/security_review.sh` with a space-separated list of immutable image references. It requires
  Gitleaks, Trivy and network access to package advisory services. The wrapper checks each input and
  returns nonzero if any command fails. Check skipped packages, unsupported operating systems, stale
  scanner data and missing services manually. A missing report is an incomplete check.
- Compare the scanner results with the actual operating system, installed versions and runtime privileges.
  The runner starts with elevated privileges to prepare mounted directories and switch identities.
  Verify the launcher and job identities with `scripts/check-runner-image.sh` on the built runner.
  The browser installation, external command-line downloads and system package repositories also need
  provenance checks. Package locks do not cover them.
- Block publication on unresolved critical or high findings. Record the affected artifact, available fix,
  owner and retest evidence for each remaining issue. A successful startup or a matching digest alone does
  not establish security. Scan the exact publication history separately before release.

## Gateway, storage and runner checks

Test a new gateway image against a disposable database before upgrading an installation. Verify
migration completion, anonymous refusal, issuance and revocation of a temporary virtual key. Check
that the gateway runs without root or Linux capabilities. Compose shares the gateway key files
through group 10001. Other application keys must remain owner-only. Helm uses secret references.
Never expose the gateway port beyond the shared loopback interface.

Run deployment/local/object-store/fixture.sh on an isolated local Docker engine. The inventory
identity must be able to list objects but must be denied reads, writes and deletes. Run
scripts/check_runner_identity.sh with the freshly built local runner image name or ID. The probe
substitutes the command handler in a disposable offline container. It checks the init process,
launcher and agent identities and uses the installed agent switch. Check real enrollment and the
split runner separately. The single-container entrypoint still needs root briefly to assign the
empty volumes before starting init. Neither init nor the launcher should retain root.

The restricted Linux launcher retains only SETUID and SETGID in its effective, permitted,
inheritable and ambient sets. It has no SETPCAP. The kernel bounding set can still contain
startup capabilities. The launcher sets no_new_privs before exec. The agent switch clears
supplementary groups, inheritable and ambient capabilities and changes all user and group IDs.
The offline check must see zero effective and permitted capabilities on the agent as well.
Keep the split topology for installations requiring a separate container boundary.

For AWS CLI updates, download both versioned Linux archives and their detached signatures.
Verify each with the [AWS CLI signing key](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
in a separate keyring and compare the full fingerprint with the published fingerprint. Update
the version and both SHA-256 values together. A build must stop on a checksum mismatch.
