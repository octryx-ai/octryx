# Cross-repository HTTP contracts

`resolve_contracts` turns declared HTTP contracts into `Link` values for `Workspace`. A declaration
only says where to look. A link is returned when the source of both revisions independently shows
the same method and path at the declared places. Equal symbol names or file paths never create a link.

The SDK reads supplied text in memory. It makes no request and imports no analysed code. Authorize
every repository before building its snapshot.

## Use

```python
from octryx_code_intelligence import Workspace
from octryx_code_intelligence.contracts import contract_snapshot, resolve_contracts

client = contract_snapshot("client", "rev-2", {
    "client.py": 'import requests\ndef load(key):\n    return requests.get(f"https://service.example/items/{key}")\n',
})
service = contract_snapshot("service", "rev-1", {
    "api.py": 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/items/{item_id}")\ndef read(item_id):\n    pass\n',
})
links, warnings = resolve_contracts([client, service], [{
    "consumer": "client", "consumer_revision": "rev-2",
    "consumer_path": "client.py", "consumer_line": 3, "consumer_operation": "load",
    "provider": "service", "provider_revision": "rev-1",
    "provider_path": "api.py", "provider_line": 3, "provider_operation": "read",
    "method": "GET", "route": "/items/{item_id}",
}])
assert not warnings
print(Workspace([client, service], links).impact(links[0].target)["paths"])
```

**Build the snapshots with `contract_snapshot`.** `Snapshot.from_files` does not record HTTP methods or
calls, so its result always yields `evidence_missing`. `contract_snapshot(repository, revision, files,
**options)` accepts the same options and adds the evidence from the same text.

A host with its own node rows calls `attach_contract_evidence(nodes, files)`, which returns
`(rows, warnings)`. The host guarantees that the rows were indexed from exactly those files.

## Declaration

All twelve fields are required and other fields are rejected.

| Field | Meaning |
| --- | --- |
| `consumer`, `provider` | Repository of a supplied snapshot. The two must differ. |
| `*_revision` | Exact revision of that snapshot |
| `*_path` | File containing the evidence |
| `consumer_line` | Line where the call expression starts |
| `provider_line` | Line where the route decorator or registration starts, not the handler line |
| `*_operation` | Qualified name of the innermost declaration around the call, or of the route handler |
| `method` | Uppercase GET, POST, PUT, PATCH, DELETE, HEAD or OPTIONS |
| `route` | Absolute path without origin, query or fragment |

Paths are compared exactly, including case and a trailing slash. Whole-segment parameters `{id}`,
`{id:int}` and `:id` are equal by position. An interpolated segment in a call counts as a parameter.
A concrete value such as `/items/42` does not match `/items/{id}`. Wildcards, optional or partial
segments and multi-segment converters are unsupported.

## Result

Links are in declaration order, with relation `consumes`, the consumer as source, the provider
handler as target and the call site as evidence. `Workspace` reports the confidence as `declared`.

Each unverified declaration yields one warning with `code`, `index`, `side`, `message` and the
declared repository names. `side` is `consumer`, `provider` or None.

| Code | Meaning |
| --- | --- |
| `invalid_declaration` | Missing, unknown or malformed field. The message names it. |
| `same_repository` | Consumer and provider are the same repository. |
| `snapshot_missing`, `revision_mismatch` | No snapshot of that repository, or another revision |
| `evidence_missing` | No HTTP evidence at the path and line |
| `operation_mismatch`, `method_mismatch`, `route_mismatch` | The evidence shows something else. |
| `path_incomplete` | A base URL, mount or prefix is not visible, so the full path is unknown. |
| `ambiguous` | The provider defines the endpoint more than once, or one call is declared for several providers. |
| `duplicate_declaration` | The contract was already linked. |

`invalid_evidence` has `repository` instead of `index` and reports malformed rows in a stored snapshot.
Two snapshots of one repository or more than 10,000 declarations raise `ValueError`.

## Evidence that is read

| Source | Complete | Incomplete |
| --- | --- | --- |
| Python calls | `requests` and `httpx` functions and named clients with an absolute URL | Interpolated or missing origin, client base URL |
| Script calls | `fetch` with a literal URL or template, and a literal `method` | Interpolated origin or base |
| FastAPI | Routes on an app, or on a router included with literal prefixes in the same file | Router included elsewhere, `root_path`, mounted app |
| Express | Named handlers in the same file on an `express()` app | `express.Router()`, app passed as a later argument |

Names must have a single, visible binding. Computed URLs and methods, inline Express handlers, calls outside
a known declaration and unreadable files produce snapshot warnings. Other clients and frameworks, including
Axios and Spring, are not read. Files above the SDK character limit are skipped, and one snapshot holds
at most 50,000 evidence rows.

An indexer with better resolution can supply rows itself. Put a list in the `http_contracts` field of
the owning declaration node:

```json
{"side": "provider", "method": "GET", "route": "/items/{}", "line": 3, "complete": true}
```

`route` uses `{}` for each parameter. Set `complete` only when every prefix was resolved. These rows are
trusted as source evidence, so never copy them from a declaration.

## Limits of a verified link

- The declaration chooses the provider. The URL origin is neither compared nor stored, and no check
  confirms that it is deployed as that provider.
- Gateways and proxies can rewrite paths. A mount in another file is not visible. Request and response
  schemas, authentication and runtime reachability are not checked.
- Script reading uses tokens, not a full parser. JSX text that looks like a call can be read as one.
- Snapshots now contain called paths in addition to route identifiers. Protect exports accordingly.
