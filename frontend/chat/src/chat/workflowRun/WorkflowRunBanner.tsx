import { useEffect, useState } from "react";

import "./workflowRun.css";
import { composerTargetOf } from "../../features/workflowRun/runtimeTargetModel";
import { readExecutionTarget, setExecutionTarget } from "../../features/devices/executionTarget";
import { useWorkflowRun } from "./useWorkflowRun";
import { RunBarLine } from "./RunBarLine";
import { RunDetails } from "./RunDetails";
import { RunNavigation } from "./RunNavigation";
import { decisionCard } from "./decisionCardModel";
import { publishRunThreadTitle, rememberRunBarOpen, runBarOpen } from "./runBarModel";
import { runChatTitle } from "./runCardModel";
import { chatSessionHref } from "../../features/workflowRun/workflowRunModel";
import { type RunAction, type RunActionValue, type WorkflowRun } from "../../features/workflowRun/workflowRunTypes";

type WorkflowRunBannerProps = {
  sessionId: string | null | undefined;
  chatTitle?: string | null;
  chatTitleSource?: string | null;
  refreshKey: unknown;
};

function sessionStore(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

// What the person entered for the run's actions, and taking one of them.
function useRunChoice(act: ReturnType<typeof useWorkflowRun>["act"]) {
  const [inputs, setInputs] = useState<Record<string, number | string>>({});

  function setInput(key: string, value: number | string) {
    setInputs((current) => ({ ...current, [key]: value }));
  }

  function valueOf(action: RunAction) {
    return action.input ? (inputs[action.key] ?? action.input.default) : null;
  }

  async function choose(action: RunAction, value?: RunActionValue) {
    const result = await act(action, value ?? valueOf(action));
    if (action.key === "resume_in_new_session" && result?.session_id) {
      window.location.assign(chatSessionHref(result.session_id));
    }
  }

  return { inputs, setInput, valueOf, choose };
}

// Keeps the composer's target and the chat header in step with the run.
function useRunThreadSync(sessionId: string | null | undefined, run: WorkflowRun | null, threadTitle: string | null) {
  const runtimeTarget = run?.runtime_target;
  useEffect(() => {
    // A device run's thread sends from the run's device and folder (the server refuses any other target).
    const target = composerTargetOf(runtimeTarget);
    const current = readExecutionTarget(sessionId);
    const same = current.kind === "device" && target?.kind === "device" && current.deviceId === target.deviceId
      && current.folder === target.folder;
    if (target && sessionId && !same) setExecutionTarget(sessionId, target);
  }, [runtimeTarget, sessionId]);
  useEffect(() => {
    // The chat header shows the Work item and the current state instead of the thread's first prompt.
    publishRunThreadTitle(sessionId, threadTitle);
  }, [sessionId, threadTitle]);
}

// Why a folded run stands still.
function RunBarReason({ run }: { run: WorkflowRun }) {
  return (
    <>
      {/* A pause's next step is the person's to take: it shows without opening the details. */}
      {run.status === "paused" && run.pause?.detail ? (
        <p className="run-bar__text" data-testid="workflow-run-bar-pause">{run.pause.detail}</p>
      ) : null}
      {run.status === "failed" && run.last_error ? (
        <p className="run-bar__text run-bar__reason" data-testid="workflow-run-bar-failure">{run.last_error}</p>
      ) : null}
    </>
  );
}

// The run bar above a run's chat (product inventory): one quiet line "Workflow · Phase n/m · State ·
// Where", the next action as one small button at its end, everything else folded into the details below it
// (collapsed by default, remembered per run for this browser tab). It loads after the messages and never blocks them.
export function WorkflowRunBanner({ sessionId, refreshKey, chatTitle, chatTitleSource }: WorkflowRunBannerProps) {
  const { run, busy, problem, act } = useWorkflowRun(sessionId, refreshKey);
  const { inputs, setInput, valueOf, choose } = useRunChoice(act);
  const [openRuns, setOpenRuns] = useState<Record<string, boolean>>({});
  const threadTitle = run ? runChatTitle(run, { title: chatTitle, titleSource: chatTitleSource }) : null;
  useRunThreadSync(sessionId, run, threadTitle);
  if (!run) return null;

  // A product owner's decision opens the card by itself: it is the reason the run waits.
  const deciding = decisionCard(run.waiting) !== null;
  const open = openRuns[run.id] ?? (deciding || runBarOpen(sessionStore(), run.id));
  const objectName = run.work_item ? `${run.work_item.key} ${run.work_item.title}`.trim() : run.title;
  const detailsId = `run-bar-details-${run.id}`;

  function setOpen(next: boolean) {
    if (!run) return;
    rememberRunBarOpen(sessionStore(), run.id, next);
    setOpenRuns((current) => ({ ...current, [run.id]: next }));
  }

  return (
    <div className="workspace__feed-banner">
      <aside className="run-bar" aria-live="polite" aria-label="Workflow run" data-testid="workflow-run-bar">
        <RunBarLine run={run} open={open} deciding={deciding} detailsId={detailsId} busy={busy}
          setOpen={setOpen} onChoose={(action) => void choose(action)} />
        {!open ? <RunBarReason run={run} /> : null}
        {open ? <RunNavigation run={run} store={sessionStore()} /> : null}
        {open ? (
          <RunDetails
            run={run}
            id={detailsId}
            objectName={objectName}
            inputs={inputs}
            setInput={setInput}
            valueOf={valueOf}
            busy={busy}
            onChoose={(action, value) => void choose(action, value)}
          />
        ) : null}
        {problem ? <div className="workspace__error">{problem}</div> : null}
      </aside>
    </div>
  );
}
