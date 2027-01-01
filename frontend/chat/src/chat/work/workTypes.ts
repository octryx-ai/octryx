

export type WorkNavKey =
  | "runs"
  | "epics"
  | "flows"
  | "board"
  | "changePlans"
  | "intake"
  | "writeback";

export type WorkFilters = {
  search: string;
  // A source key of workSourceModel.ts (empty: every source).
  sourceType: string;
  sourceProject: string;
  sourceStatuses: string[];
  workState: string;
  syncState: string;
  assignees: string[];
  labels: string[];
  automationMode: string;
  fixVersions: string[];
  sprints: string[];
};
