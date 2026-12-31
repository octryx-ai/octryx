import { liveState } from "./liveText";
import { currentText } from "../observability/opsText";
// The row menu of Operations › Live: acknowledge a problem, abort a run, open an item's chat or stop its device job.
// Abort and stop are confirmed first; every action shows its outcome as a notice and reloads the view.
import type { ReactNode } from "react";

import type { useConfirmAction } from "../../../features/confirm/useConfirmAction";
import { ActionMenu, type ActionMenuItem } from "../../../features/workflowSurfaces/ActionMenu";
import { abortRun, acknowledgeOpsProblem, loadRunActions, stopDeviceJob } from "../../../features/operations/operationsApi";
import { acknowledgeable, canAbortCandidate, canStopJob, openHref, type ActionContext } from "../../../features/operations/operationsActions";
import { problemWords } from "../../../features/operations/operationsWords";
import { type OpsItem, type OpsProblem, type OpsRun } from "../../../features/operations/operationsTypes";
import type { Row } from "./OperationsLiveCells";

type MenuInput = {
  ctx: ActionContext;
  confirm: ReturnType<typeof useConfirmAction>;
  reload: () => Promise<void>;
  setNotice: (notice: string) => void;
};

// Shows the outcome of an action as a notice, then reloads.
async function act({ setNotice, reload }: MenuInput, work: () => Promise<void>, done: string) {
  try {
    await work();
    setNotice(done);
  } catch (failure) {
    setNotice(failure instanceof Error ? failure.message : currentText("The action failed.", "Die Aktion ist fehlgeschlagen."));
  }
  await reload();
}

// Abort only when the run offers it to this viewer (its reason field too), after a confirmation.
async function askAbort({ confirm, reload, setNotice }: MenuInput, run: OpsRun) {
  setNotice("");
  let offered;
  try {
    offered = (await loadRunActions(run.id)).find((action) => action.key === "abort");
  } catch (failure) {
    setNotice(failure instanceof Error ? failure.message : currentText("The run could not be read.", "Der Lauf konnte nicht gelesen werden."));
    return;
  }
  if (!offered) {
    setNotice(currentText(`“${run.title}” cannot be aborted by you right now.`, `Du kannst „${run.title}“ derzeit nicht abbrechen.`));
    return;
  }
  confirm.ask({
    title: currentText(`Abort “${run.title}”?`, `„${run.title}“ abbrechen?`),
    body: <p className="ops-confirm">{currentText("The run stops now and cannot be resumed. Its running steps and device jobs are stopped; finished work, branches and pull requests stay as they are.", "Der Lauf endet sofort und kann nicht fortgesetzt werden. Aktive Schritte und Geräteaufträge stoppen. Abgeschlossene Arbeiten, Branches und Pull Requests bleiben erhalten.")}</p>,
    confirmLabel: currentText("Abort run", "Lauf abbrechen"),
    field: offered.input ? { label: offered.input.label || currentText("Reason", "Grund"), placeholder: currentText("Why it is stopped (optional)", "Grund für den Abbruch (optional)") } : undefined,
    run: async (reason) => { await abortRun(run.id, reason); await reload(); },
    done: currentText(`“${run.title}” was aborted.`, `„${run.title}“ wurde abgebrochen.`),
  });
}

function askStop({ confirm, reload }: MenuInput, run: OpsRun, item: OpsItem) {
  if (!item.job) return;
  const jobId = item.job.id;
  confirm.ask({
    title: currentText(`Stop the job of “${item.title}”?`, `Auftrag von „${item.title}“ stoppen?`),
    body: <p className="ops-confirm">{currentText("The device stops this item's job now. The run itself keeps going and may start the item again.", "Das Gerät stoppt den Auftrag für diesen Vorgang sofort. Der Lauf selbst wird fortgesetzt und kann den Vorgang erneut starten.")}</p>,
    confirmLabel: currentText("Stop job", "Auftrag stoppen"),
    run: async () => { await stopDeviceJob(jobId); await reload(); },
    done: currentText(`The job of “${item.title}” in “${run.title}” was stopped.`, `Der Auftrag von „${item.title}“ in „${run.title}“ wurde gestoppt.`),
  });
}

export function liveRowMenu(input: MenuInput): (row: Row) => ReactNode {
  const { ctx } = input;
  const ackItems = (problems: OpsProblem[]): ActionMenuItem[] => acknowledgeable(problems, ctx).map((problem) => ({
    label: currentText(`Acknowledge “${problemWords(problem)}”`, `„${liveState(problemWords(problem))}“ bestätigen`),
    onSelect: () => void act(input, () => acknowledgeOpsProblem(problem.key), currentText(`Hidden until it happens again: ${problem.title || problemWords(problem)}`, `Bis zum nächsten Auftreten ausgeblendet: ${problem.title || liveState(problemWords(problem))}`)),
  }));

  const menu = (row: Row) => {
    const items: ActionMenuItem[] = row.kind === "run"
      ? [
        ...ackItems(row.run.problems),
        ...(canAbortCandidate(row.run) ? [{ label: currentText("Abort run…", "Lauf abbrechen…"), danger: true, onSelect: () => void askAbort(input, row.run), testId: "ops-abort" }] : []),
      ]
      : [
        ...(row.item.sessionId ? [{ label: currentText("Open item chat", "Chat zum Vorgang öffnen"), onSelect: () => window.location.assign(openHref(row.item.sessionId, row.run.workspace?.id)) }] : []),
        ...ackItems(row.item.problems),
        ...(canStopJob(row.item.job, ctx) ? [{ label: currentText("Stop job…", "Auftrag stoppen…"), danger: true, onSelect: () => askStop(input, row.run, row.item), testId: "ops-stop-job" }] : []),
      ];
    const name = row.kind === "run" ? row.run.title : row.item.title;
    return items.length ? <ActionMenu row={{ objectName: name }} items={items} /> : null;
  };
  return menu;
}
