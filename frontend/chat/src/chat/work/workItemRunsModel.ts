// The runs of a Work item: which one waits for a person, and where that person continues. Pure: no React.
import { chatSessionHref, opensChat } from "../../features/workflowRun/workflowRunModel";
import type { RunRow } from "../../features/workflowRun/workflowRunTypes";
import { specStudioHref } from "../specStudio/specStudioAddress";

const PERSON_WAITS = ["waiting_for_reply", "awaiting_confirmation", "awaiting_approval", "awaiting_tool_approval", "functional_acceptance"];
const SPEC_APPROVAL = "spec_approval";
const PERSON_REASONS = [SPEC_APPROVAL, "product_owner_approval"];

export type RunNextStep = { label: string; href: string; needsYou: boolean };

export function runNeedsPerson(run: RunRow): boolean {
  if (run.status === "paused") return true;
  return run.status === "waiting"
    && (PERSON_WAITS.includes(run.waiting_kind ?? "") || PERSON_REASONS.includes(run.waiting_reason ?? ""));
}

/** Runs waiting for a person first, so none is counted away behind newer ones; otherwise the given order. */
export function runsNeedingYouFirst(runs: RunRow[]): RunRow[] {
  return runs.filter(runNeedsPerson).concat(runs.filter((run) => !runNeedsPerson(run)));
}

/** Null when the run has no page to continue on. */
export function runNextStep(run: RunRow): RunNextStep | null {
  const needsYou = runNeedsPerson(run);
  if (run.status === "waiting" && run.waiting_reason === SPEC_APPROVAL) {
    return { label: "Review the spec", href: specStudioHref(run.id), needsYou };
  }
  if (!run.session_id || !opensChat(run)) return null;
  const label = !needsYou ? "Open the chat" : run.status === "paused" ? "Open paused run" : "Open decision";
  return { label, href: chatSessionHref(run.session_id), needsYou };
}
