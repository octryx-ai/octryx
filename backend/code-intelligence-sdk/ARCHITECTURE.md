# Code Intelligence SDK phases

## 00 · Scope and alternatives

The graph answers which dependencies have evidence at one revision. Decision history belongs to Knowledge. Execution, approvals and cancellation belong to Workflow. The host owns authorization, repository mirrors, storage, indexing and publication. A standalone consumer can use an in-memory graph, the CLI or its own indexer.

| Option | License evidence | Decision |
| --- | --- | --- |
| [Tree-sitter](https://github.com/tree-sitter/tree-sitter), [Python binding](https://github.com/tree-sitter/py-tree-sitter), [Java grammar](https://github.com/tree-sitter/tree-sitter-java/blob/master/LICENSE) | MIT | Reuse the host parser optionally for Java. Review each new grammar independently. |
| [SCIP](https://github.com/sourcegraph/scip) | Apache-2.0 for the protocol repository | Candidate interchange format for compiler-resolved references. Evaluate indexers separately. No SCIP importer is shipped. |
| [Language Server Protocol](https://github.com/microsoft/language-server-protocol) | MIT for code, CC BY 4.0 for documentation | Keep live language services in the host. Each server has its own installation and licensing requirements. |
| [Joern](https://github.com/joernio/joern) | Apache-2.0 | Evaluate separately if semantic data-flow analysis becomes necessary. Its runtime and graph lifecycle exceed the needs of this read-only explorer. |
| [CodeGraphContext](https://github.com/CodeGraphContext/CodeGraphContext) | MIT | Useful overlap in graph indexing and agent tooling. A second service would duplicate the host's repository lifecycle and access checks. |
| [NetworkX](https://github.com/networkx/networkx/blob/main/LICENSE.txt) | BSD-3-Clause | Good for offline algorithms. The host needs incremental adjacency queries with explicit row limits and a shared evidence contract. |
| [GitNexus](https://github.com/abhigyanpatwari/GitNexus/blob/main/LICENSE) | PolyForm Noncommercial 1.0.0 | Excluded from product dependencies and code reuse because general commercial use is required. |

This is a dependency selection record. Verify the exact release, license notices and transitive dependencies before adopting any additional package.

## 01 · Portable graph

Snapshot schema 1 binds a repository to a revision. Node identity is local to that snapshot. Workspace joins namespace identifiers by repository and revision and accept only explicit links. Crossing a repository boundary requires the consumer to authorize every input. The package has no mandatory service, database, provider or model dependency.

## 02 · Extraction

The native adapters are shared by the application and Snapshot. Python uses AST scope and import analysis. JavaScript and TypeScript use masked source patterns and import resolution. Java uses the optional parser with a line-based fallback. Go, C and C++ get file-level coverage in the portable adapter. The separate python_graph helper provides a compact Python-only projection with its own local IDs. Do not mix IDs between projections.

Resource extraction covers selected literal references in JSON, YAML, XML, SQL and configuration formats. Runtime suffixes require a unique match with at least two path components. Helm values and Argo CD mappings are candidates. They indicate file-level dependencies, with no rendering or guarantee that a particular deployment uses the changed key. No input source is executed. Dynamic dispatch, generated code, reflection, aliases and runtime overrides can leave gaps.

## 03 · Change and evidence

Resolve the requested side of unified diffs to the innermost known symbols or file nodes. Include unmatched paths and limits in the result. Traverse incoming edges breadth first. Prefer explicit dependency evidence over containment for ties. Keep one explanation per reachable node. Cycles terminate at visited nodes. The SQL adapter requests one extra row and checks the frontier at the depth limit. A context query treats the requested radius as its scope and exposes deeper neighbors in limits_reached.

## 04 · Host integration

The application checks workspace access and repository read policy, scopes queries to a published run and serializes agent responses explicitly. Resource files contribute graph metadata without generating raw resource chunks. `code_graph` returns `resource_diagnostics` with `unresolved_sql_count`, `unresolved_runtime_count`, `warning_count`, `warnings_truncated` and `scan_incomplete`. SQL counts distinct file and line pairs. A partial scan can only give a lower bound, while a shortened warning list alone does not imply a partial scan. These counts precede the warning limits, so a host never has to interpret warning text. Failed artifact reads stop publication, and failed row writes roll back to the savepoint. Existing installations must rebuild their graph for new extraction rules. Reverting the host and rebuilding the old projection is the rollback path. No database migration is required.

## 05 · Acceptance

Build the wheel with the repository's pinned build constraints. Install it into a clean environment without the host and run unittest discovery against the SDK tests. Run the host integration and architecture checks separately. For real history, compare both sides of a commit, check the selected revision and verify each sampled path against source lines. Compare file IDs, endpoints, relation, confidence and line between the wheel and the host. Keep private acceptance material outside the repository.

### Failure boundaries

The API and worker bind the graph adapters at startup. A completed source sync commits before the graph refresh opens its own session. A failed graph write rolls back only that refresh. A reader must still check the published revision against the authorized source head.

A file impact query starts with the file and its code declarations, including methods referenced without a file import. Both adapters use the same declaration types. A file consumes one slot before declarations. When the remaining slots cannot cover all declarations, the result reports `seed_limit`. An exact node ID selects a single node. Resource files retain file-level impact semantics. Each path identifies its actual starting node.

## Change evidence

[Change source resolution](SOURCE_RESOLUTION.md) connects repository history to readable work items.
The SDK checks identity offline. The host authorizes access and retrieves the evidence.
