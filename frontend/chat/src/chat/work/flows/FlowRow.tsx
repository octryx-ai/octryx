// One flow: its state, cost and last run at a glance with the everyday actions; when it runs, who else may start it and
// its removal sit under "Flow settings", shown only to those who may change it.
import { useEffect, useRef, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { chatSessionHref } from "../../../features/workflowRun/workflowRunModel";
import { ConfirmAction } from "./ConfirmAction";
import { FlowEditor } from "./FlowEditor";
import { FlowMore } from "./FlowSection";
import { FlowTime } from "./FlowTime";
import { failure, message, say, useFlowText, type Message } from "./flowText";
import { SchedulePicker } from "./SchedulePicker";
import { lastTriggerText } from "./whenModel";
import { costLine, cronFromPicked, flowPath, newPicked, pausedText, pickedFromCron, runWord, scheduleText, type Flow, type Picked } from "./workFlowsModel";

const NOT_CHANGED = message("The flow was not changed.", "Der Flow wurde nicht geändert.");
const NOT_STARTED = message("The flow did not start.", "Der Flow ist nicht gestartet.");
const NOT_REMOVED = message("The flow was not removed.", "Der Flow wurde nicht entfernt.");

type FlowRowProps = { flow: Flow; isNew: boolean; workspaceId: string; onChanged: () => void; onOpen: (runId: string) => void };

export function FlowRow({ flow, isNew, workspaceId, onChanged, onOpen }: FlowRowProps) {
  const { locale, t } = useFlowText();
  const row = useRef<HTMLElement>(null);
  useEffect(() => { if (isNew) row.current?.scrollIntoView({ block: "nearest" }); }, [isNew]);
  const [problem, setProblem] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const [opened, setOpened] = useState(false);
  const act = (tail: string, init: RequestInit, fallback: Message) => {
    if (busy) return;
    setProblem(null);
    setBusy(true);
    readJson(flowPath(flow.id, tail), init).then(onChanged).catch((error) => setProblem(failure(error, fallback)))
      .finally(() => setBusy(false));
  };
  const patch = (body: Record<string, unknown>) => act("", { method: "PATCH", body: JSON.stringify(body) }, NOT_CHANGED);
  const last = flow.runs[0];
  return (
    <article ref={row} className={`work-flows__row${isNew ? " work-flows__row--new" : ""}`} data-testid="work-flows-row" aria-busy={busy}>
      <strong className="work-flows__name">{flow.name}</strong>
      {isNew ? <span role="status">{t("Just made", "Gerade erstellt")}</span> : null}
      <span data-testid="work-flows-state">{flow.active ? scheduleText(flow.schedule, locale) : pausedText(flow, locale)}</span>
      {flow.active && flow.nextRunAt ? <span>{t("Next: ", "Nächster Lauf: ")}<FlowTime value={flow.nextRunAt} /></span> : null}
      <span data-testid="work-flows-cost">{costLine(flow, locale)}</span>
      <span>{last ? `${t("Last run", "Letzter Lauf")}: ${runWord(last, locale)}` : t("No run yet", "Noch kein Lauf")}</span>
      {flow.lastTrigger ? <span data-testid="work-flows-trigger">{lastTriggerText(flow.lastTrigger, locale)}</span> : null}
      <div className="work-flows__actions">
        {last?.sessionId ? (
          <a className="work-area__button" data-testid="work-flows-run-link" href={chatSessionHref(last.sessionId)}>
            {last.status === "waiting" ? t("Open the decision", "Entscheidung öffnen") : t("Open the session", "Sitzung öffnen")}
          </a>
        ) : null}
        {last ? <button type="button" className="work-area__button" onClick={() => onOpen(last.id)}>{t("Open the last brief", "Letztes Briefing öffnen")}</button> : null}
        {flow.mayRun ? <button type="button" className="work-area__button" disabled={busy} onClick={() => act("/run", { method: "POST" }, NOT_STARTED)}>{t("Run now", "Jetzt ausführen")}</button> : null}
        {flow.mayChange ? (
          <button type="button" className="work-area__button" disabled={busy} onClick={() => patch({ active: !flow.active })}>
            {flow.active ? t("Pause", "Pausieren") : t("Resume", "Fortsetzen")}
          </button>
        ) : null}
        <button type="button" className="work-area__button" aria-expanded={opened} onClick={() => setOpened(!opened)}>
          {opened ? t("Close", "Schließen") : flow.mayChange ? t("Edit blocks", "Blöcke bearbeiten") : t("Show blocks", "Blöcke anzeigen")}
        </button>
      </div>
      {flow.mayChange ? <FlowSettings flow={flow} busy={busy} onPatch={patch} onRemove={() => act("", { method: "DELETE" }, NOT_REMOVED)} /> : null}
      {opened ? <FlowEditor flowId={flow.id} workspaceId={workspaceId} onDone={onChanged} when={flow.when} loopThreshold={flow.loopThreshold} /> : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </article>
  );
}

function FlowSettings({ flow, busy, onPatch, onRemove }: {
  flow: Flow; busy: boolean; onPatch: (body: Record<string, unknown>) => void; onRemove: () => void;
}) {
  const { t } = useFlowText();
  const [editing, setEditing] = useState<Picked | null>(null);
  return (
    <FlowMore title={t("Flow settings", "Flow-Einstellungen")} testId="work-flows-settings">
      {editing ? (
        <div className="work-flows__edit">
          <SchedulePicker picked={editing} onChange={setEditing} />
          <div className="work-flows__actions">
            <button type="button" className="work-area__button work-area__button--primary" disabled={busy}
              onClick={() => { onPatch({ schedule: cronFromPicked(editing) }); setEditing(null); }}>{t("Save", "Speichern")}</button>
            <button type="button" className="work-area__button" onClick={() => setEditing(null)}>{t("Cancel", "Abbrechen")}</button>
          </div>
        </div>
      ) : (
        <button type="button" className="work-area__button" onClick={() => setEditing(pickedFromCron(flow.schedule) ?? newPicked())}>
          {t("Change when", "Zeitplan ändern")}
        </button>
      )}
      <label className="admin-panel__checkbox"><input type="checkbox" checked={flow.othersMayRun} disabled={busy}
        onChange={() => onPatch({ others_may_run: !flow.othersMayRun })} />{t("Others may run it now", "Andere dürfen ihn sofort ausführen")}</label>
      <ConfirmAction busy={busy} label={t("Remove", "Entfernen")} confirm={t("Remove it", "Endgültig entfernen")} keep={t("Keep it", "Behalten")}
        confirmTestId="work-flows-remove-confirm" onConfirm={onRemove}
        question={t(`Remove “${flow.name}”? It stops running and leaves this list. Its past runs keep their history.`,
          `„${flow.name}“ entfernen? Der Flow läuft nicht mehr und verschwindet aus dieser Liste. Der Verlauf bisheriger Läufe bleibt erhalten.`)} />
    </FlowMore>
  );
}
