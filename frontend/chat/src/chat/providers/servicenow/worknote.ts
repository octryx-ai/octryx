import { readJson } from "../../../features/format/adminPanelHelpers";

const item = (id: string) => `/api/v1/secure-work/work-items/${encodeURIComponent(id)}`;
// Section C: without `confirm` the server only answers what would be sent (needs_confirmation); with it, it posts.
const worknoteBody = (noteAt: string | null, confirm: boolean) => JSON.stringify({ ...(noteAt ? { note_at: noteAt } : {}), confirm });

export function previewWorknote(workItemId: string, noteAt: string | null): Promise<unknown> {
  return readJson<unknown>(`${item(workItemId)}/servicenow-worknote`, { method: "POST", body: worknoteBody(noteAt, false) });
}

export function sendWorknote(workItemId: string, noteAt: string | null): Promise<unknown> {
  return readJson<unknown>(`${item(workItemId)}/servicenow-worknote`, { method: "POST", body: worknoteBody(noteAt, true) });
}
