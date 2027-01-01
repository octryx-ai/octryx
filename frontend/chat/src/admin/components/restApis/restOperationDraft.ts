import type { OdataTemplate, PaginationType, WriteCapability } from "./restApisApi";

export type PresetChoice = "inherit" | "none" | OdataTemplate | "";
export type ScopeRow = { param: string; value: string };
export type GrantDraft = {
  role: string;
  workspaceId: string;
  scope: ScopeRow[];
  bodyScope: ScopeRow[];
  filterField: string;
  filterValue: string;
};
export type OverlayDraft = Record<string, { description: string; hidden: boolean; value: string }>;
export type PaginationDraft = {
  type: PaginationType;
  cursor_path: string;
  cursor_param: string;
  offset_param: string;
  limit_param: string;
  page_size: string;
  next_path: string;
};
export type OperationDraft = {
  enabled: boolean;
  llmName: string;
  llmDescription: string;
  readOnly: boolean;
  overlay: OverlayDraft;
  grants: GrantDraft[];
  responseSelect: string;
  recordsPath: string;
  pagination: PaginationDraft;
  capability: WriteCapability;
  idempotent: boolean;
  // "" means set by hand: the records path and pages above are sent as they are.
  presetChoice: PresetChoice;
};

export function paginationBody(draft: PaginationDraft): Record<string, unknown> {
  const body: Record<string, unknown> = { type: draft.type };
  const keep = (name: keyof PaginationDraft) => { if (draft[name].trim()) body[name] = draft[name].trim(); };
  if (draft.type === "cursor") { keep("cursor_path"); keep("cursor_param"); }
  if (draft.type === "offset") {
    keep("offset_param"); keep("limit_param");
    if (draft.page_size.trim()) body.page_size = Number(draft.page_size);
  }
  if (draft.type === "next_url") keep("next_path");
  return body;
}
