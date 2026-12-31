import type { ConnectorKind } from "./connectorTypes";
import type { PageTree, ReleasesBlock } from "./scopeTypes";
import type { GitRepositoryFields } from "./gitRepositoryScope";
import type { RestKnowledgeForm } from "./rest/restSourceForm";
export type RecordTable = "incident" | "problem";

export type FormState = GitRepositoryFields & {
  key: string;
  kind: ConnectorKind;
  keys: string;
  // Whole spaces, or page trees (a root page and every page below it; whole spaces may be kept too).
  scopeMode: "spaces" | "trees";
  pageTrees: PageTree[];
  jql: string;
  knowledgeBases: string;
  tables: RecordTable[];
  articleQuery: string;
  recordQuery: string;
  products: string;
  version: string;
  limit: string;
  state: "active" | "paused";
  scheduleEnabled: boolean;
  scheduleInterval: string;
  // A source connector's stored releases block, carried unchanged (it is edited in its own drawer); null when off.
  releases: ReleasesBlock | null;
  // The named connection (its id, or "default") this connector reads with;
  // empty: each space, project or table uses the connection that binds it.
  connectionId: string;
  cluster: string;
  namespaces: string;
  rest: RestKnowledgeForm;
};
