// The way from Work › Runs into a run's chat and back. The chat address carries only its session, so the list's
// filters wait in this browser tab.
import { rememberRunBarOpen } from "./runBarModel";

const RETURN_KEY = "octryx.runs.return.";
const LIST_PARAMS = ["workspace_id", "runs_status", "runs_workflow"];
export const RUN_MARK_PARAM = "runs_at";

type ReadStore = Pick<Storage, "getItem"> | null;
type WriteStore = Pick<Storage, "setItem" | "removeItem"> | null;

export function tabStore(): Storage | null {
  try {
    return window.sessionStorage ?? null;
  } catch {
    return null;
  }
}

/** Opens the run's details on arrival and keeps the list's address for the way back. */
export function rememberRunOrigin(store: WriteStore, runId: string, listSearch: string) {
  rememberRunBarOpen(store, runId, true);
  try {
    store?.setItem(RETURN_KEY + runId, listSearch);
  } catch {
    // Blocked storage: the way back is the unfiltered list.
  }
}

/** Only known list parameters are read back, so stored text never decides where the link leads. */
export function runReturnHref(store: ReadStore, run: { id: string; project_id?: string | null }): string {
  let stored = "";
  try {
    stored = store?.getItem(RETURN_KEY + run.id) ?? "";
  } catch {
    stored = "";
  }
  const from = new URLSearchParams(stored);
  const next = new URLSearchParams({ area: "work", work_view: "runs" });
  for (const key of LIST_PARAMS) {
    const value = from.get(key) || (key === "workspace_id" ? run.project_id : "");
    if (value) next.set(key, value);
  }
  next.set(RUN_MARK_PARAM, run.id);
  return `/chat?${next.toString()}`;
}
