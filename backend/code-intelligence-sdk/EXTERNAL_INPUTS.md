# External schemas and runtime profiles

Use the Python SDK with a caller-authorized repository revision and separately authorized
schema exports. The host supplies text in memory. The SDK does not connect to a database,
read environment variables, open referenced files or execute SQL. Keep host configuration
outside untrusted repositories. Never let a repository choose which external sources a
service is allowed to read.

## One analysis

```python
from octryx_code_intelligence import (
    SqlDatabase, SqlPlan, analyze_external, load_external_config,
)

config = load_external_config(r'''{
  "version": 1,
  "schemas": [
    {"source": "before", "anchor": "sqlserver/upgrade.sql", "dialect": "sqlserver"}
  ],
  "profiles": [
    {
      "name": "stage",
      "roots": {"${APP_DIR}": "settings"},
      "mounts": [{"name": "shared", "mountPath": "/srv/data", "subPath": "current"}],
      "volumes": {"shared": "assets"}
    }
  ]
}''')
plan = SqlPlan((SqlDatabase(migrations=("sqlserver/upgrade.sql",)),))
files = {
    "sqlserver/upgrade.sql": "CREATE INDEX ix ON item(label);",
    "app.ini": "file=${APP_DIR}/options.json\nlimit=/srv/data/limits.json",
    "settings/options.json": "{}",
    "assets/current/limits.json": "{}",
}
result = analyze_external(
    "example", "revision-1", files, config=config, sql_plan=plan, profile="stage",
    schemas={"before": "CREATE TABLE item (id int, label varchar(64));"},
)
assert not result.incomplete
assert result.sql.unresolved == result.runtime.unresolved == 0
snapshot = result.snapshot.as_dict()
```

The optional top-level lists are independent. Every profile has all four fields. Use
empty objects and an empty list for unused entries. When profiles exist, select one
explicitly. Run separate analyses per service and environment with their respective file
inventories. Each profile applies to the entire supplied inventory. Absolute or variable paths without a matching
binding in the selected profile stay open even with a unique suffix match. Mounts describe one
container. A volume maps to a repository directory and a subPath is resolved below it.
Supply paths only. Never pass passwords, key material or a complete environment dump.

## Evidence and boundaries

- Each source ID maps to one DDL string. Supply exactly the listed IDs. Use a schema-only
  export from **before** the first migration, with consistent qualification of identifiers.
  An anchor is an existing planned SQL path identifying the database. The SDK adds the
  export to that database's unordered baseline. The input plan stays unchanged.
- Supported dialect labels are `postgres` and `sqlserver`. The label is a caller assertion.
  The SDK checks plan hints and looks for a recognizable table or view. It cannot validate
  a complete dialect, prove branch execution or establish the live database state.
- External definitions have virtual paths under `_external_sql/<dialect>/<source>.sql`.
  They are never runtime targets. Reviewers need permission to see their identifiers.
  Treat graph exports as restricted metadata. Use `result.external_paths` to distinguish
  virtual files from paths at the repository revision.
- `result.revision` is the supplied revision. The snapshot identity also includes a digest
  of the effective plan, external texts, profile and bindings. Use it when caching analyses.
  Review `result.sql.missing_tables` and `result.runtime.gaps`. An absent SQL plan leaves
  `result.sql` unset. A limited SQL scan preserves the snapshot, sets `result.incomplete` and
  omits the SQL gap report. Standalone `sql_reference_gaps` raises `SqlGapsIncompleteError`.
- `external_code_graph(files, sources, resources, resource_texts, ...)` accepts the native
  graph's four arguments and the same configuration keywords. Use the returned
  `external_context.fingerprint` alongside the repository revision. The caller controls
  persistence and authorization. Existing graph calls do not activate this integration.

## Automatic Knowledge indexing in the Octryx host

Set `OCTRYX_CODE_GRAPH_INPUTS` on each indexing process and graph reader to the same
absolute path outside all repository trees. Supply a regular UTF-8 JSON file of at most
64 MiB. Restrict write access to operators and replace the file atomically. Symlinks at
the file path are rejected. Keep this file out of source control and restrict read access.
Do not supply secrets, data dumps or connection strings. Grant access to a schema only
if everyone allowed to see the target graph may see its identifiers and relationships.

Use the Octryx code repository ID as the key. The configuration below requires a
repository containing `patch.sql` and no repository SQL plan.

```json
{
  "version": 1,
  "repositories": {
    "repository-id": {
      "config": {
        "version": 1,
        "schemas": [{"source": "before", "anchor": "patch.sql", "dialect": "postgres"}],
        "profiles": [
          {"name": "stage", "roots": {"/etc/app": "settings"}, "mounts": [], "volumes": {}}
        ]
      },
      "profile": "stage",
      "schemas": {"before": "CREATE TABLE item(label text);"},
      "sql_plan": {"version": 1, "databases": [{"migrations": ["patch.sql"]}]}
    }
  }
}
```

All four entry fields are required. Use `null` for an unused profile or host plan and
`{}` for no schema texts. If the repository already provides an SQL plan, set the host
plan to `null`. Conflicting plans and incomplete external scans stop graph publication.

After a complete Knowledge Git sync, the host checks the repository entry even if the
commit is unchanged. A changed or removed entry triggers a rebuild at the next sync or
index run. There is no file watcher. An unset variable or absent entry selects ordinary
indexing. An unreadable configured file fails the check. Failed graph refreshes do not
undo a completed Knowledge import. A previous graph can remain available until a
successful rebuild. Removing an entry alone does not revoke access to historical graphs.
