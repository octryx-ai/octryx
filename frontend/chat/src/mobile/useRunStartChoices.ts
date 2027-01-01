// What a run started from the phone can choose from: the Workspace's workflows and where the run can work. Each is
// loaded on its own, and a failure of either can be read again.

import { useEffect, useState } from "react";
import { readRuntimeTargetChoices, type RuntimeTargetChoices } from "../features/workflowRun/runtimeTargetModel";
import { loadRuntimeTargets, loadStartable } from "./mobileApi";
import { readStartable, type StartableFlow } from "./mobileTasksModel";

/** A terminal run needs a terminal; on the phone only the Server and the person's Macs make sense. */
function phoneTargets(raw: unknown): RuntimeTargetChoices {
  const choices = readRuntimeTargetChoices(raw);
  const options = choices.options.filter((option) => option.target.kind !== "terminal");
  const fallback = options.some((option) => option.key === choices.default) ? choices.default : (options[0]?.key ?? "");
  return { options, default: fallback };
}

export function useRunStartChoices(projectId: string) {
  const [flows, setFlows] = useState<StartableFlow[] | null>(null);
  // null until the places are known: a start without one would silently go to the Server.
  const [targets, setTargets] = useState<RuntimeTargetChoices | null>(null);
  const [failed, setFailed] = useState<{ flows?: boolean; targets?: boolean }>({});
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    setFailed({});
    setTargets(null);
    void loadStartable(projectId)
      .then((raw) => alive && setFlows(readStartable(raw)))
      .catch(() => alive && setFailed((current) => ({ ...current, flows: true })));
    void loadRuntimeTargets(projectId)
      .then((raw) => alive && setTargets(phoneTargets(raw)))
      .catch(() => alive && setFailed((current) => ({ ...current, targets: true })));
    return () => {
      alive = false;
    };
  }, [projectId, attempt]);

  return { flows, targets, failed, reload: () => setAttempt((current) => current + 1) };
}
