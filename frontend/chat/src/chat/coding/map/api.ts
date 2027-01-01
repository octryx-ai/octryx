// Response shapes of the Workspace code graph service. `null` always means unknown, never zero.

export type RepositoryGraphState = "ready" | "stale" | "indexing" | "failed" | "not_indexed";

export type WorkspaceStatus = "ready" | "partial" | "truncated" | "no_repositories" | "graph_not_indexed";

export type ImpactStatus = WorkspaceStatus | "repository_unavailable" | "revision_mismatch" | "node_not_found"
  | "needs_clarification" | "node_not_loaded";

export type RepositoryWarning = { repository: string; warning: string };

export type GraphRepository = {
  id: string;
  name: string;
  state: RepositoryGraphState;
  run_id: string | null;
  revision: string | null;
  revision_kind: "commit" | "index_run" | null;
  warnings: string[];
  recorded: { files: number; nodes: number; edges: number; unresolved_references: number } | null;
  loaded: {
    nodes: number; edges: number; omitted_nodes: number; omitted_edges: number; limits_reached: string[];
  } | null;
};

export type GraphCoverage = {
  scope: string;
  repositories_requested: number;
  repositories_available: number;
  repositories_indexed: number;
  unavailable_repository_ids: string[];
  skipped_repository_ids: string[];
  unresolved_references: number;
};

export type WorkspaceSummary = {
  max_selection?: number;
  workspace_id: string;
  status: WorkspaceStatus;
  repositories: (GraphRepository & { counts: { nodes: number; edges: number } | null })[];
  totals: { repositories_counted: number; nodes: number; edges: number };
  node_types: Record<string, number>;
  relations: Record<string, number>;
  coverage: GraphCoverage;
  limits_reached: string[];
  warnings: RepositoryWarning[];
};

export type ImpactNode = {
  id: string;
  local_id: string;
  repository: string;
  revision: string;
  external_id: string | null;
  node_type: string;
  name: string | null;
  qualified_name: string | null;
  route_path: string | null;
  language: string | null;
  path: string;
  line_start: number | null;
  line_end: number | null;
  confidence: string | null;
};

export type ImpactEdge = {
  id: string;
  source_node_id: string;
  target_node_id: string;
  relation: string;
  confidence: string | null;
  line: number | null;
  path?: string;
};

export type ImpactPath = {
  node_id: string;
  repository: string;
  revision: string;
  path: string;
  line: number | null;
  distance: number;
  direct: boolean;
  node_ids: string[];
  edge_ids: string[];
  relations: string[];
  reference_lines: (number | null)[];
  confidence: string[];
  evidence: "static" | "candidate" | "structure";
  test_candidate: boolean;
};

export type ImpactTest = {
  node_id: string;
  repository: string;
  revision: string;
  path: string;
  line: number | null;
  reason: "tested_by" | "test_node" | "test_path" | "manifest_check";
  source_node_id?: string;
  edge_id?: string;
  confidence?: string | null;
};

export type ImpactCandidate = {
  id: string;
  external_id: string | null;
  node_type: string;
  name: string | null;
  path: string;
  line_start: number | null;
  line_end: number | null;
  repository: string;
  revision: string;
};

export type ContractWarning = {
  code: string;
  message: string;
  index?: number;
  side?: string | null;
  consumer?: string;
  provider?: string;
  repository?: string;
};

export type WorkspaceImpact = {
  workspace_id: string;
  repository_id: string;
  revision: string | null;
  status: ImpactStatus;
  truncated: boolean;
  seed_ids: string[];
  nodes: ImpactNode[];
  edges: ImpactEdge[];
  paths: ImpactPath[];
  affected_files: { repository: string; revision: string; path: string }[];
  test_candidates: ImpactTest[];
  candidates: ImpactCandidate[];
  repositories: GraphRepository[];
  coverage: GraphCoverage;
  limits: { depth: number; max_nodes: number };
  limits_reached: string[];
  contract_link_count: number;
  contract_warnings: ContractWarning[];
  warnings: RepositoryWarning[];
  warning_count: number;
};

export type CodeLocation = { repository: string; revision: string; path: string };

/** A lead about one requested file, from history, rules or its kind. It is never a result of the code graph. */
export type ChangeInsight = CodeLocation & {
  /** revision_link, history, protected, check or decision. */
  kind: string;
  code: string;
  related_repository?: string | null;
  related_path?: string | null;
  commit?: string | null;
  ticket?: string | null;
  work_item_id?: string;
  /** The title of the work item, or of the remote issue when only `source_url` is set. */
  work_item_title?: string;
  /** https://github.com/owner/repo/issues/N. Only when no work item is linked. */
  source_url?: string | null;
  subject?: string | null;
  count?: number | null;
  /** Only on history entries whose work item or remote issue is known. */
  rationale?: RationaleExcerpt[];
};

/** A word-for-word excerpt of a work item or issue description. `line` is where it starts, counted from 1. */
export type RationaleExcerpt = { kind: "problem" | "cause" | "decision"; quote: string; line: number };

/** The combined impact of many files. It has no single start, so it carries no chains. */
export type ChangeImpact = {
  workspace_id: string;
  status: "ready" | "partial" | "truncated";
  repositories: GraphRepository[];
  affected_files: CodeLocation[];
  test_candidates: CodeLocation[];
  /** The requested files that were really used as a start. */
  analyzed_files: CodeLocation[];
  limits_reached: string[];
  /** Absent when the service does not provide them. */
  insights?: ChangeInsight[];
  /** True when the leads could not be read completely. The graph result is still valid. */
  insights_unavailable?: boolean;
};

export type ImpactSelection = {
  repository_ids: string[];
  repository_id: string;
  revision: string;
  query?: string;
  path?: string;
  node_id?: string;
};
