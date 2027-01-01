// The triage routing of one Workspace: loaded with its startable workflows, edited in place, saved as a whole.
import { useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { startableWorkflowsPath } from "../../../features/workflowRun/workflowRunRequests";
import { type StartableWorkflow } from "../../../features/workflowRun/workflowRunTypes";
import { failure, message as words, type Message } from "../flows/flowText";
import {
  readTriageRouting,
  triageRoutingError,
  triageRoutingPath,
  triageRoutingPayload,
  type RouteRow,
  type TriageRouting,
} from "./triageRoutingModel";

type Result = { ok: boolean; text: Message };
const invalid = words("The server's answer was not the triage routing.", "Die Serverantwort enthielt keine gültige Triage-Zuordnung.");

/** Stores the routing; `saved` is what the server now has, null when nothing usable came back. */
async function storeTriageRouting(projectId: string, { rows, defaults }: TriageRouting): Promise<{ saved: TriageRouting | null; result: Result }> {
  try {
    const payload = await readJson<unknown>(triageRoutingPath(projectId), {
      method: "PUT", body: JSON.stringify(triageRoutingPayload(rows, defaults)),
    });
    const saved = readTriageRouting(payload);
    if (!saved) return { saved, result: { ok: false, text: invalid } };
    return { saved, result: { ok: true, text: words("Saved. Triage runs that complete from now on use these routes.",
      "Gespeichert. Ab jetzt abgeschlossene Triagen verwenden diese Zuordnung.") } };
  } catch (error) {
    return { saved: null, result: { ok: false,
      text: failure(error as Error, words("The triage routing could not be saved.", "Die Zuordnung konnte nicht gespeichert werden.")) } };
  }
}

export function useTriageRouting(projectId: string) {
  const [routing, setRouting] = useState<TriageRouting | null>(null);
  const [workflows, setWorkflows] = useState<StartableWorkflow[]>([]);
  const [problem, setProblem] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Result | null>(null);

  useEffect(() => {
    let current = true;
    setRouting(null); setProblem(null); setMessage(null);
    readJson<unknown>(triageRoutingPath(projectId)).then((payload) => {
      if (!current) return;
      const read = readTriageRouting(payload);
      if (read) setRouting(read);
      else setProblem(invalid);
    }).catch((error) => { if (current) setProblem(failure(error, words("The triage routing could not be loaded.", "Die Zuordnung konnte nicht geladen werden."))); });
    readJson<{ workflows: StartableWorkflow[] }>(startableWorkflowsPath(projectId))
      .then((payload) => { if (current) setWorkflows(payload.workflows ?? []); })
      .catch(() => { if (current) setWorkflows([]); });
    return () => { current = false; };
  }, [projectId]);

  const setRows = (rows: RouteRow[]) => {
    if (!routing) return;
    setRouting({ ...routing, rows });
    setMessage(null);
  };
  const save = async () => {
    if (!routing?.canEdit || busy || triageRoutingError(routing.rows)) return;
    setBusy(true);
    setMessage(null);
    const { saved, result } = await storeTriageRouting(projectId, routing);
    if (saved) setRouting(saved);
    setMessage(result);
    setBusy(false);
  };

  return { routing, workflows, problem, busy, message, setRows, save };
}
