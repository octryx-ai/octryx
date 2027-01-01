// One cancellable read of the graph explorer, with its own time limit.
import { readJson } from "../../../features/format/adminPanelHelpers";
import { GRAPH_ERRORS } from "./entityGraphErrors";

/** Longer than an ordinary admin read, but never endless; GRAPH_ERRORS.timeout names the same number of seconds. */
export const GRAPH_LOAD_TIMEOUT_MS = 90_000;

export type GraphLoad<T> = { answer: Promise<T>; cancel: () => void };

export function startGraphLoad<T>(url: string): GraphLoad<T> {
  // Without AbortController the read keeps the shared admin limit; the caller still drops a superseded answer.
  if (typeof AbortController === "undefined") return { answer: readJson<T>(url), cancel: () => {} };
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, GRAPH_LOAD_TIMEOUT_MS);
  const answer = readJson<T>(url, { signal: controller.signal })
    .catch((error: unknown) => {
      if (!timedOut) throw error;
      throw Object.assign(new Error(GRAPH_ERRORS.timeout), { status: 0, code: "timeout" });
    })
    .finally(() => clearTimeout(timer));
  return { answer, cancel: () => { clearTimeout(timer); controller.abort(); } };
}
