import { useRef, useState } from "react";
import { readJson } from "../../features/api/chatApiClient";
import { actionReady, runActionRequest, runViewPath } from "../../features/workflowRun/workflowRunRequests";
import { type RunAction, type RunActionValue, type WorkflowRun } from "../../features/workflowRun/workflowRunTypes";

type FoundDecision = { run: WorkflowRun } | { run: null; problem: string };

async function readDecision(runId: string): Promise<FoundDecision> {
  try {
    const payload = await readJson<{ run: WorkflowRun }>(runViewPath(runId));
    if (payload.run?.id === runId) return { run: payload.run };
    return { run: null, problem: "The current decision is unavailable." };
  } catch {
    return { run: null, problem: "The current decision is unavailable or you no longer have access." };
  }
}

// One run's open decision: read on demand, answered with the viewer's own permissions, one request at a time.
export function useWorkflowDecision(runId: string) {
  const [open, setOpen] = useState(false);
  const [run, setRun] = useState<WorkflowRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [inputs, setInputs] = useState<Record<string, number | string>>({});
  const pending = useRef(false);

  async function load() {
    setRun(null);
    setInputs({});
    const found = await readDecision(runId);
    if (found.run) setRun(found.run);
    else setProblem(found.problem);
  }

  async function show() {
    if (pending.current) return;
    pending.current = true;
    setOpen(true);
    setBusy(true);
    setProblem("");
    try { await load(); } finally { pending.current = false; setBusy(false); }
  }

  const close = () => { setOpen(false); setRun(null); };

  const valueOf = (action: RunAction): RunActionValue =>
    action.input ? inputs[action.key] ?? action.input.default : null;

  async function choose(action: RunAction) {
    if (!run || pending.current || !run.actions.includes(action) || !actionReady(action, valueOf(action))) return;
    pending.current = true;
    setBusy(true);
    setProblem("");
    const request = runActionRequest(run, action, valueOf(action));
    try {
      const payload = await readJson<{ run: WorkflowRun }>(request.path, {
        method: "POST", body: JSON.stringify(request.body),
      });
      setRun(payload.run?.id === runId ? payload.run : null);
      setInputs({});
    } catch {
      // Never repeat a refused action: discard the stale card and read the viewer's current permissions.
      setProblem("The action was refused. Check the current decision before acting again.");
      await load();
    } finally { pending.current = false; setBusy(false); }
  }

  const change = (key: string, value: number | string) => setInputs(current => ({ ...current, [key]: value }));

  return { open, run, busy, problem, show, close, valueOf, choose, change };
}
