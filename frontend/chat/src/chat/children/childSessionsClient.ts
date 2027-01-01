import { readJson } from "../../features/api/chatApiClient";
import { readChildren, type ChildSession } from "./childSessionsModel";

const base = (sessionId: string) => `/api/v1/sessions/${encodeURIComponent(sessionId)}/children`;

export async function loadChildSessions(sessionId: string): Promise<ChildSession[]> {
  return readChildren(await readJson<unknown>(base(sessionId)));
}

export async function cancelChildSessions(sessionId: string, sessionIds?: string[]): Promise<void> {
  await readJson<unknown>(`${base(sessionId)}/cancel`, {
    method: "POST",
    body: JSON.stringify(sessionIds?.length ? { session_ids: sessionIds } : {}),
  });
}
