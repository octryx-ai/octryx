# Octryx Code Intelligence

[Trace a work item through Git, deployment manifests and runtime observations](DELIVERY.md).

Find what may depend on a change, inspect the evidence for each step and choose tests to run. The Python 3.12+ wheel works without an Octryx service or database. The optional Java extra adds Tree-sitter. See [architecture and dependencies](ARCHITECTURE.md) and [external schemas and runtime profiles](EXTERNAL_INPUTS.md).

## Review a change

From the Octryx checkout, install with `python -m pip install './backend/code-intelligence-sdk[java]'`. Then run these commands in a trusted local Git repository.

```sh
octryx-impact --repo . --revision HEAD~1 --compare HEAD --format text
octryx-impact --repo . --revision HEAD~1 --compare HEAD --side head --format text
octryx-impact --repo . --revision HEAD --export /tmp/project-graph.json
octryx-impact --snapshot /tmp/project-graph.json --symbol handle --path src/api.py
```

The first comparison finds consumers of old or deleted code. The second finds consumers of changed and newly added code. Compare both reports when files move. Results refer to committed objects. Uncommitted changes are excluded. For a working-tree patch, pass the patch and base revision to `Snapshot.changes` in Python.

Use `--format text` for a compact list and the default JSON for automation. An arrow such as `parse <-[calls @12]- handle` means handle calls parse on line 12. The location before the chain points to the dependent definition. Inspect `reference_lines`, `edge_ids` and `node_ids` for each hop. File containment alone is excluded from the review list.

- Narrow duplicate names with `--path` or select an exact `--node-id` from the candidates. Use `--path` alone for a configuration file.
- Increase `--depth` (1–32) or `--max-nodes` (1–10,000) when the result shows a limit. The node bound includes the starting nodes.
- Repeat `--include 'src/*.py'` to define the input scope. This replaces the default extensions. An asterisk can span directories. A filtered result describes that subset only.
- Export writes a new file and refuses to overwrite it. Exports contain paths, symbol and route identifiers, source coordinates and relations. Protect them like repository metadata. Reuse them only within the original authorization scope.

## Python

```python
from octryx_code_intelligence import Snapshot

graph = Snapshot.from_files("service", "rev-1", {
    "parser.py": "def parse(): return 1\n",
    "api.py": "from parser import parse\ndef handle(): return parse()\n",
    "tests/test_api.py": "from api import handle\ndef test_handle(): assert handle() == 1\n",
})
report = graph.impact("parse", depth=4)
print(report["review_files"], report["test_candidates"])
patch = "--- a/parser.py\n+++ b/parser.py\n@@ -1 +1 @@\n-def parse(): return 1\n+def parse(): return 2\n"
print(graph.changes(patch, side="base", expected_revision="rev-1")["paths"])
```

Callers supply trusted revision identities. A patch has no reliable built-in proof of its base commit. The SDK rejects a mismatched expected revision. The Git CLI resolves the commits itself. Store `graph.as_dict()` as JSON and restore it with `Snapshot.from_dict(data)`. To plug in another indexer use `Snapshot(repository, revision, nodes, edges)`. Each node requires a unique string id, relative path and node_type. Use 1-based inclusive line_start and line_end for diff matching. Each edge requires id, source_node_id, target_node_id and relation. Include confidence and line for evidence. Sources depend on targets.

## Connect repositories

```python
from octryx_code_intelligence import Link, Ref, Snapshot, Workspace

client = Snapshot.from_files("client", "rev-2", {"client.py": "def submit(): pass\n"})
consumer = Ref("client", "rev-2", client.impact("submit")["seed_ids"][0])
provider = Ref("service", "rev-1", graph.impact("handle")["seed_ids"][0])
contract = Link(consumer, provider, "consumes", "client.py", 1)
workspace = Workspace([graph, client], [contract])
print(workspace.impact(provider)["paths"])
```

The example declares a link supplied by the caller. Production links need independently verified contract evidence. The SDK checks membership, revision and location. It cannot verify a human assertion. Same names never create cross-repository links. Authorize each input before creating a workspace.

## Public modules

A host may import the names in `__all__` of the modules listed here. Every other module is internal
and can change without notice.

- `octryx_code_intelligence`: snapshots, workspaces, dependency graphs and traversal
- `octryx_code_intelligence.diffs`: changed paths and lines of a unified diff
- `octryx_code_intelligence.entities`: entities read from resource files
- `octryx_code_intelligence.formats`: supported file names and suffixes
- `octryx_code_intelligence.graph_assembly`: complete code and resource graphs from supplied text
- `octryx_code_intelligence.history`: commit anchors and issue references
- `octryx_code_intelligence.architecture`: Repository and file identities and dependency classifications
- `octryx_code_intelligence.change_evidence`: Commit references and suggested checks
- `octryx_code_intelligence.change_impact`: File locations and impacts across repositories
- `octryx_code_intelligence.contract_declarations`: Declared integration contracts
- `octryx_code_intelligence.contract_evidence`: Evidence supporting a contract
- `octryx_code_intelligence.contracts`: Contract resolution across repositories
- `octryx_code_intelligence.delivery`: Correlation of ticket commits with delivery observations
- `octryx_code_intelligence.delivery_channel`: Exchange of observations through a ConfigMap
- `octryx_code_intelligence.delivery_git`: Collection from Git mirrors with a YAML loader the caller supplies
- `octryx_code_intelligence.delivery_postgres`: Read-only index check on a connection the caller supplies
- `octryx_code_intelligence.delivery_proof`: Assessment of build, checkout and outcome evidence
- `octryx_code_intelligence.delivery_signals`: Review candidates from delivery evidence
- `octryx_code_intelligence.delivery_watch`: Bounded observation history in a local file
- `octryx_code_intelligence.manifest_contracts`: Manifest updates declared in CI scripts
- `octryx_code_intelligence.external_analysis`: Analysis of external inputs
- `octryx_code_intelligence.external_manifest`: External input definitions
- `octryx_code_intelligence.git_objects`: Validation of full commit identifiers
- `octryx_code_intelligence.historical_insights`: Historical change evidence
- `octryx_code_intelligence.lineage`: First-parent commit history and deployment pins
- `octryx_code_intelligence.protected_structure`: Structural counts without content
- `octryx_code_intelligence.rationale`: Source excerpts and their starting lines
- `octryx_code_intelligence.revision_evidence`: References to repository revisions
- `octryx_code_intelligence.source_resolution`: Matching work items to repository, tracker and issue identities
- `octryx_code_intelligence.sql_manifest`: SQL input definitions
- `octryx_code_intelligence.sql_plan`: SQL analysis planning
- `octryx_code_intelligence.resources`: resource dependencies and input limits
- `octryx_code_intelligence.traversal`: bounded traversal and test candidates
- `octryx_code_intelligence.native.extract`: source code graph extraction
- `octryx_code_intelligence.native.outline`: Python outlines
- `octryx_code_intelligence.native.outline_java`: Java outlines

## Interpret results

| Result | Meaning |
| --- | --- |
| ready | The requested static query completed within the selected scope. |
| partial | Inspect warnings, skipped files and unmatched changes. |
| truncated | A bound cut off traversal or change processing. |
| needs_clarification | Several nodes match. Select one by id. |
| node_not_found | No exact match in the selected revision and scope. |

CLI exits with 0 for ready, partial or truncated, 1 for missing or ambiguous selections and 2 for errors. Check the status field in automation. A successful export indicates that the snapshot was written. Check its warnings before using it.

Each path is one shortest explanation. A static path consists of extracted dependencies. A candidate may contain an inferred link, a declared contract or an import through a containing file. A structural path describes ownership. Test candidates come from explicit tested_by edges, test node types or paths. They have not been executed. Empty results cannot certify a safe change.

## Octryx host

Use MCP `code_graph_summary` to inspect the index and `code_graph_search` for discovery. Call `code_graph_impact` with repository, query or node_id, optional path, project_id, depth and max_nodes. Host bounds are six hops and 50 nodes. Inspect graph.commit_hash, warnings, limits_reached and coverage. Host readiness describes the query. Check warnings independently. Reindex after upgrading to populate the new relationships. The offline Workspace API joins authorized repositories. MCP impact is scoped to one repository per call.

## Trace the reason for a change

Run `octryx-impact --repo . --symbol calculate --history --format text` in a trusted checkout.
For a file use `--path src/calculate.py`. Add `--revision <commit>` to inspect an earlier snapshot.
The CLI reads Git locally. It reports the last change to the definition line and recent file changes
(up to five commits per seed, three seeds), including candidate issue references. It omits commit
messages, identities and shallow boundary commits. A signature edit can postdate the original design.

With Octryx, call MCP `code_graph_impact` with a repository and node_id. Chat tools
`code_impact` and `code_affected` use the same decision lookup. Set `include_decisions=false`
for a graph-only query. Pass ISO dates in `as_of` for validity and `observed_on` for the observation
cutoff. Dates filter leads and qualify statements within the selected graph. They do not restore
an old checkout, historical permissions or an old Knowledge index.

1. Inspect `decision_context.history` and the link basis on each record. A file change can affect
   several functions. A ticket reference alone does not establish intent.
2. Verify each candidate via `knowledge_read` using the signal's evidence_key. Check alternatives,
   limitations, later withdrawals and unresolved questions before describing the current behavior.
3. Report gaps from `coverage.limits`. Retrieval checks the repository Workspace only, up to
   three distinct ticket references plus a path query, eight hits per query and three current
   source revisions. It reads the match and the end of the revision with bounded windows.
   A missing result leaves the rationale unknown.

Git lookup requires a fresh graph with a pinned commit in its configured mirror. Refresh the mirror
after upgrade. Graph-enabled mirrors default to depth 32, others to 1. Repository configuration
`history_depth` accepts integers clamped to 1–256. Older changes and earlier names may be missing.

For archive-only Knowledge snapshots, an operator can supply file history without copying a Git checkout.
The immutable source directory must end with the workspace id, repository id and full commit id.
Place a trusted JSON file named `history-<commit>.json` under the repository's code-intelligence
storage directory, outside the checkout. Use `{"revision": "<commit>", "files": {"relative/path":
{"digest": "<sha256 of exact file bytes>", "history": {"commits": [], "warnings": []}}}}`.
Generate the history with `history_anchors(checkout, commit, {"path": relative_path})` from the
same approved repository. Only file-level leads are accepted. Refresh the metadata on each
new revision and rebuild older unversioned graphs. Missing or changed bytes suppress the lead.

### Knowledge synchronization

The host refreshes active, graph-enabled Knowledge snapshot repositories after a successful complete
Git pass. The workspace, connector, commit and admitted blob hashes must agree. A partial pass does
not publish a new graph. The linked Bitbucket Data Center OIDC REST reader collects file histories
at the pinned commit (up to 1,000 paths, five commits per path, bounded by four minutes). It stores
identifiers and dates without messages or identities. A connector without that reader can still
provide file and symbol links. An empty history is not evidence that a file never changed.

Knowledge search can return up to five code_candidates linked by a ticket key, exact repository file
or technical identifier from a passage. Use its repository and node_id in code_graph_impact. Matches
are scoped to active, readable repositories on the current connector head. Historical and product-
filtered searches omit these current-state suggestions.
Among the first ten hits, the host considers workspace matches scoring at least 20% of the best
positive workspace score. For unavailable scores or a nonpositive maximum it uses the first three
workspace hits. Explicit query matches on a ticket key or repository path bypass the score filter. Check the cited text before explaining intent.

Snapshot.from_files includes DDL declarations, column references, configuration keys, literal script
and documentation links, and attribute rules. A column_reference records a name used by an index
when the declaration is missing or ambiguous. A file can be present with no parsed structure. Dynamic
SQL, evaluated script variables and generated deployment values may be unresolved. Review warnings
and edge types before selecting a test plan.

## Coverage and safe reuse

A path query includes code declarations and SQL tables and views defined in the file. It does not treat a column mention as a declaration. Inspect `seed_ids` to see where the traversal started. For a large file, increase the node budget or choose a symbol. An exact node ID restricts the query to that node. A filtered export retains its scope warning after reload. Invalid coordinates, stale rows and malformed snapshots are rejected. The CLI checks the serialized size before creating an export.

Python module imports can resolve under source roots. Java imports use the declared package and type. Literal dynamic imports and statically resolvable resource references are candidates. The indexer never executes repository scripts to recover computed names. Check warnings for unresolved dispatch, ambiguous imports and unsupported syntax. A static dependency is evidence of a possible effect. It does not establish why someone made a change.

## Resolving migration and deployment references

The static graph can link an unqualified table to a schema selected by an explicit, single-schema
PostgreSQL `SET search_path` on a preceding line. Use fully qualified names in scripts with multiple
schemas. Unqualified names in separate scripts do not inherit session state. Literal declarations in
supported PL/pgSQL `DO` blocks describe possible changes, including conditional branches. The SDK
also reads a single static CREATE TABLE, CREATE INDEX or ALTER TABLE statement inside an ordinary
single-quoted EXECUTE argument. It preserves source lines and ignores concatenations, variables,
format calls and multi-statement strings. The scanner never runs SQL or infers the branch taken.
Scan independent databases separately if they share object names.

Directory names and filename suffixes such as `postgres/` or `schema-mssql.sql` provide dialect hints.
A single explicit PostgreSQL search path also provides a hint. Distinct unambiguous dialects exclude
cross-file matches. Mixed hints do not disambiguate candidates. These conventions cannot establish
which migrations ran, their order or which database a shared script belongs to.

If deployment metadata establishes a mount, pass the mapping to the graph builder. Keys are absolute
runtime directory prefixes or variable tokens. Values are directories relative to the repository root.

```python
from octryx_code_intelligence.graph_assembly import portable_graph

files = {"app/settings.ini": "input=/mnt/config/rules.json", "config/rules.json": "{}"}
graph = portable_graph(files, runtime_roots={"/mnt/config": "config"})
```

The same keyword is available on `code_graph` and `Snapshot.from_files`. Only supply bindings verified for the current deployment.
When a file defines a bound variable as an absolute path, bind that path too so the SDK can verify agreement.
The longest matching directory prefix wins. Missing targets under a binding stay unresolved. Bindings
do not grant access to files outside the supplied inputs. Rebuild stored graphs after changing scope or bindings.

## Analysing a specific database revision

Use an explicit plan when one checkout contains multiple databases, archived patches or parallel
migration histories. The caller supplies the baseline and file order for the revision being examined.
Without a plan the graph retains its repository-wide matching rules.

```python
from octryx_code_intelligence import Snapshot, SqlDatabase, SqlPlan, runtime_roots_from_mounts

files = {
    "schema.sql": "CREATE TABLE app.task (id int);",
    "db/current.sql": "change.sql",
    "db/change.sql": "ALTER TABLE app.task ADD label text;",
    "db/index.sql": "CREATE INDEX by_label ON app.task(label);",
    "settings.ini": "input=/mnt/data/rules.json",
    "config/live/rules.json": "{}",
}
database = SqlDatabase.from_pointer(
    baseline=("schema.sql",), pointer="db/current.sql", files=files, following=("db/index.sql",)
)
plan = SqlPlan((database,))
roots = runtime_roots_from_mounts(
    [{"name": "data", "mountPath": "/mnt/data", "subPath": "live"}], volumes={"data": "config"}
)
snapshot = Snapshot.from_files("example", "v2", files, sql_plan=plan, runtime_roots=roots)
```

Alternatively use `SqlDatabase(baseline=("schema.sql",), migrations=("db/change.sql", "db/index.sql"))`.
The pointer helper accepts a single sibling SQL filename. Rebuild the plan for each revision.
All paths are repository-relative and each SQL file belongs to at most one database. Baseline files
see each other. A migration sees its baseline, earlier migrations and its own file. The order applies
between files only. This is static visibility, without replaying data changes, drops or rollbacks.
Unlisted SQL files remain in the graph as a separate group. To measure only a selected history, pass
only its files using `plan.select_sql(files)`. This returns SQL only. Keep the full repository graph
separate for historical analysis. Both `portable_graph` and `code_graph` accept `sql_plan`. For the latter include all
planned files in the resource inputs and check `scan_incomplete` before relying on counts.

Use normalized volume mounts for one container and verified volume-to-repository mappings.
The helper rejects unknown volumes, nested mounts and dynamic expressions. It does not render
templates, inspect a cluster or read mounted content. Omit bindings when the source is unknown.

### Selecting SQL during native repository indexing

Place `octryx-sql-plan.json` at the repository root and include it in the indexed revision.
The native indexer reads the plan from the authorized resource snapshot on every rebuild.
Without this file, repository-wide SQL resolution remains the default.

```json
{
  "version": 1,
  "databases": [
    {"baseline": ["schema.sql"], "pointer": "db/current.sql", "following": ["db/index.sql"]},
    {"baseline": ["audit/base.sql"], "migrations": ["audit/change.sql"]}
  ]
}
```

Use one entry per database. Specify `migrations` directly or supply a `pointer` to a text file
containing a sibling SQL filename and optional `following` paths. Choose a pointer file that the
repository scanner includes. For instance, `db/current.sql` can contain just `change.sql`.
An arbitrary `.txt` file is outside the default native resource selection. Unknown fields, duplicate keys,
missing planned files and unsupported versions invalidate the plan. The loader accepts up to 100
databases and 10,000 paths. Normal repository input limits still apply.

The native graph retains file nodes for archived SQL. Only planned SQL contributes declarations,
relationships and unresolved SQL counts. Non-SQL resources and code remain in scope. To reproduce this
selection in a standalone process, call `load_sql_plan(files[SQL_PLAN_PATH], files)` and pass the result
as `sql_plan=plan, planned_sql_only=True` to `Snapshot.from_files`, `portable_graph` or `code_graph`.
The SDK does not look for a plan on disk.

### PostgreSQL migrations with a known initial schema

If the connection settings establish a single initial schema, set `default_schema` on that database
in the plan. This is optional and applies only to the listed files. For example:

```json
{
  "version": 1,
  "databases": [{
    "default_schema": "app",
    "baseline": ["schema.sql"],
    "migrations": ["changes.sql", "indexes.sql"]
  }]
}
```

Use a simple unquoted PostgreSQL identifier. Explicitly qualified names are unchanged. Each script
starts with the configured schema. A single-schema `SET search_path` overrides it. A reset or an
ambiguous path closes the scope until another supported assignment. Do not infer a schema from a
directory, repository name or the most frequent table prefix.

In this mode a recognized create-if-missing fallback refers to the existing table when one earlier
definition is visible. A `LIKE` clause copies column names available at creation and records a table
dependency. Later changes to the source do not change the copy. These rules describe static dependencies.
They do not establish that a branch ran or that an object survived a drop, rename or rollback.

The planned scan also reads a bounded subset of PL/pgSQL loops that add columns from literal
`VALUES` rows. It checks the catalog predicate, identifiers, format arguments and all type fragments.
Unsupported expressions leave the loop out. No SQL is executed. A baseline guarded by a catalog
lookup describes the intended table shape. It cannot prove which schema contained a matching object
at runtime. Keep independent databases in separate groups and check the incomplete flag before
interpreting the number of open references.

### Prerequisites and unresolved references

Set `"prerequisite_header": "require"` per database to follow leading `-- require: sibling.sql`
directives before each migration. Only exact, case-sensitive sibling names are accepted. Block
comments are skipped. Missing, cyclic or contradictory requirements invalidate the plan.
Planned SQL Server files support a limited literal column cursor and `DEFAULT ... FOR` references.
Use `sql_reference_gaps(files, sql_plan=plan)` for sites and grouped missing tables. It raises
`SqlGapsIncompleteError` on limits. Use `runtime_reference_gaps(files, runtime_roots=bindings)`
for runtime candidates. Check `incomplete` and verify mounts independently before binding them.


## Resolving change sources

Use `history.issue_references` to keep each distinct reference, including the project and host when given.
Use `source_resolution.scoped_keys` with the verified remote to find candidate keys. Include the native
record ID for ServiceNow links. Restrict the search to readable records in the current workspace.
Apply `matches_source` to all candidates and use a result only when exactly one record matches.
A missing or ambiguous identity supplies no rationale.

The built-in systems cover Jira, ServiceNow, GitHub, GitLab, Bitbucket Cloud, Azure Boards and platform
keys. To add a tracker, pass a `SourceSystem` alongside the existing systems to `SourceResolver`.
The host supplies records and controls access. The SDK performs no remote requests.
The Octryx host can also read a missing GitHub.com issue through an authorized connection for a selected
repository. A cache hit still requires authorization. Other trackers need synchronized work items.
Existing snapshots without issue references need a new revision or a forced history refresh.

See [Change sources and evidence](SOURCE_RESOLUTION.md) for supported references, a runnable example,
access checks and troubleshooting.
