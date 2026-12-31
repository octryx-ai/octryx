# Model gateway

Policy, admission, credentials, budget and audit for governed model calls. Subpackages: `data_policy` (classification
gate), `inbound` (external coding agents), `litellm` (the governed LiteLLM client); each has its own README.

Contracts other packages read are separate lower packages that import no service using them: `model_cost`,
`model_dispatch` (owners, turn), `model_access` (alias policy), `gateway_contract` (errors, refusals, alias record,
driver), `data_policy_contract` and `secret_scan`. Import them there, not through this package.

## Invariants

- An unregistered dispatch owner key gets no admission (`model_dispatch.owners.dispatch_owner`);
  `tests/model_gateway/test_dispatch_owner_inventory.py` fails on a dispatch site missing from the inventory.
- Workspace admission reads each project's own row; no caller passes a policy or config, an empty scope is
  `needs_configuration`, and a missing or inactive project is denied (`dispatch_admission.resolve_workspace_admission`).
- A governed cost source is read only from the `litellm_gateway` driver, and a `gateway_reported` turn without a
  positive reported cost settles as `gateway_cost_not_reported` (`model_cost.contract.resolve_governed_usage_cost`).

## Request lifetime

The runtime shares a monotonic deadline and a maximum of six send attempts across retries and target changes
within one model request. A nested request can only tighten those limits. Each new model step after a tool
result starts a separate request. A possible charge stops automatic retries.

Governed work item analysis also shares an outer deadline and attempt allowance across its model requests.
The allowance adds one first attempt per permitted request to a single shared retry allowance. Before each
step and alias change, the estimate must fit the remaining run budget. These checks do not interrupt a tool
already in progress or reserve funds across concurrent workers. Independent chat turns have separate limits.

Budget estimates include serialized tool definitions and the effective output limit. An unresolved charge
under a cumulative cap follows the configured unpriced-model policy. A warning leaves the reported amount
unchanged. Blocking requires the outstanding cost to be resolved or the policy window to expire.

On the Responses route the workflow applies the coding engine's model limit before admission. The selected
alias must pass workspace policy and capability checks. The relay preserves usage even when JSON strings
contain Unicode line separators. A stream that has already started must end explicitly on failure.

A governed call records usage by attempt ID. An unusable answer with reported usage still incurs that usage.
An uncertain charge without usage is marked unknown. Budget and usage operations use short sessions that do
not commit the caller's work. When a caller supplies a connection with a transaction or already holds a SQLite
write lock, the ledger joins through a savepoint. In that case the caller's rollback can also undo the ledger row.
If the caller is cancelled during settlement, the short write finishes before cancellation propagates.
This does not guarantee persistence during a database outage or process failure. Two independent client
requests do not share an attempt ID.
