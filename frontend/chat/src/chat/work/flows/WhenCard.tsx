// The Start of a flow's line: what starts it besides its schedule. Who may change the flow adds a change (a type this
// Workspace can bind, optionally one source, a filter, a quiet window) or removes one; each save is checked by the
// server and shown in its words.
import { useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { localWhenTypes } from "./flowLabels";
import { FlowField, FlowMore } from "./FlowSection";
import { failure, message, say, useFlowText, type Message } from "./flowText";
import { filterLabel, readWhen, readWhenTypes, type When, whenBody, whenText, type WhenType } from "./whenModel";
import { flowPath, whenPath, whenTypesPath } from "./workFlowsModel";

const EMPTY: When = { type: "", source: "", filter: {}, quietMinutes: 0 };
const NOT_SAVED = message("The change was not saved.", "Die Änderung wurde nicht gespeichert.");
const LIMIT_SAVED = message("Limit saved.", "Grenze gespeichert.");

export function WhenCard({ flowId, workspaceId, when, mayChange, loopThreshold = 3 }: {
  flowId: string; workspaceId: string; when: When[]; mayChange: boolean; loopThreshold?: number;
}) {
  const { locale, t } = useFlowText();
  const [listed, setTypes] = useState<WhenType[]>([]);
  const [saved, setSaved] = useState<When[]>(when);
  const [draft, setDraft] = useState<When>(EMPTY);
  const [problem, setProblem] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const types = localWhenTypes(listed, locale);
  useEffect(() => {
    readJson(whenTypesPath(workspaceId)).then((payload) => setTypes(readWhenTypes(payload))).catch(() => setTypes([]));
  }, [workspaceId]);
  const save = (next: When[]) => {
    setProblem(null);
    setBusy(true);
    readJson(whenPath(flowId), { method: "PUT", body: JSON.stringify(whenBody(next)) })
      .then((payload) => { setSaved(readWhen((payload as { flow?: { when?: unknown } })?.flow?.when)); setDraft(EMPTY); })
      .catch((error) => setProblem(failure(error, NOT_SAVED))).finally(() => setBusy(false));
  };
  const add = () => save([...saved, { ...draft,
    filter: Object.fromEntries(Object.entries(draft.filter).filter(([, value]) => value.trim())) }]);
  const chosen = types.find((item) => item.type === draft.type);
  return (
    <div className="flow-editor__when" data-testid="flow-when">
      <strong>{t("Start", "Start")}</strong>
      <span className="work-flows__hint">{saved.length ? t("On its schedule, and when:", "Nach Zeitplan und wenn:")
        : t("On its schedule or when started by hand.", "Nach Zeitplan oder von Hand gestartet.")}</span>
      <ul className="flow-editor__when-list">
        {saved.map((item, index) => (
          <li key={`${item.type}-${index}`} data-testid="flow-when-item">
            {whenText(item, types, locale)}
            {mayChange ? <button type="button" className="work-area__button" disabled={busy} onClick={() => save(saved.filter((_, at) => at !== index))}>{t("Remove", "Entfernen")}</button> : null}
          </li>
        ))}
      </ul>
      {mayChange ? (
        <div className="flow-editor__when-add">
          <select className="admin-users__toolbar-select" aria-label={t("Start when", "Starten, wenn")} value={draft.type}
            onChange={(event) => setDraft({ ...EMPTY, type: event.target.value })}>
            <option value="">{t("Also start when…", "Auch starten, wenn…")}</option>
            {types.map((item) => <option key={item.type} value={item.type}>{item.title}</option>)}
          </select>
          {chosen ? <WhenDraft chosen={chosen} draft={draft} busy={busy} onChange={setDraft} onAdd={add} /> : null}
        </div>
      ) : null}
      {saved.length && mayChange ? <LoopLimit flowId={flowId} threshold={loopThreshold} /> : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </div>
  );
}

function WhenDraft({ chosen, draft, busy, onChange, onAdd }: {
  chosen: WhenType; draft: When; busy: boolean; onChange: (next: When) => void; onAdd: () => void;
}) {
  const { locale, t } = useFlowText();
  const from = t("From", "Aus");
  const quiet = t("Quiet minutes", "Ruhige Minuten");
  return (
    <>
      <FlowField label={from}>
        {chosen.sources.length ? (
          <select className="admin-users__toolbar-select" aria-label={from} value={draft.source}
            onChange={(event) => onChange({ ...draft, source: event.target.value })}>
            <option value="">{t("Any source", "Jede Quelle")}</option>
            {chosen.sources.map((source) => <option key={source} value={source}>{source}</option>)}
          </select>
        ) : (
          <input className="admin-panel__input" aria-label={from} value={draft.source}
            placeholder={t("Any system, or the name of one", "Jedes System oder der Name eines Systems")}
            onChange={(event) => onChange({ ...draft, source: event.target.value.trim() })} />
        )}
      </FlowField>
      <FlowMore title={t("Only some changes (optional)", "Nur bestimmte Änderungen (optional)")} testId="flow-when-filters">
        {chosen.filterable.map((name) => (
          <FlowField key={name} label={filterLabel(name, locale)}>
            <input className="admin-panel__input" aria-label={filterLabel(name, locale)} value={draft.filter[name] ?? ""}
              onChange={(event) => onChange({ ...draft, filter: { ...draft.filter, [name]: event.target.value } })} />
          </FlowField>
        ))}
        <FlowField label={quiet}>
          <input className="admin-panel__input" type="number" min={0} max={1440} aria-label={quiet} value={draft.quietMinutes}
            onChange={(event) => onChange({ ...draft, quietMinutes: Math.max(0, Number(event.target.value) || 0) })} />
        </FlowField>
      </FlowMore>
      <button type="button" className="work-area__button work-area__button--primary" disabled={busy} onClick={onAdd}>{t("Add", "Hinzufügen")}</button>
    </>
  );
}

function LoopLimit({ flowId, threshold }: { flowId: string; threshold: number }) {
  const { locale, t } = useFlowText();
  const [limit, setLimit] = useState(threshold);
  const [note, setNote] = useState<Message | null>(null);
  const [problem, setProblem] = useState<Message | null>(null);
  const save = () => {
    setNote(null);
    setProblem(null);
    readJson(flowPath(flowId), { method: "PATCH", body: JSON.stringify({ loop_threshold: limit }) })
      .then(() => setNote(LIMIT_SAVED)).catch((error) => setProblem(failure(error, NOT_SAVED)));
  };
  return (
    <FlowMore title={t("Loop protection", "Schutz vor Schleifen")} testId="flow-loop-limit">
      <span className="work-flows__hint">{t("Pauses after this many starts on one item in a day:",
        "Pausiert nach so vielen Starts für einen Eintrag an einem Tag:")}</span>
      <input className="admin-panel__input" type="number" min={3} max={100} value={limit}
        aria-label={t("Starts on one item per day", "Starts für einen Eintrag pro Tag")}
        onChange={(event) => { setNote(null); setLimit(Math.max(3, Number(event.target.value) || 3)); }} />
      <button type="button" className="work-area__button" onClick={save}>{t("Save", "Speichern")}</button>
      {note ? <span className="work-flows__note" aria-live="polite">{say(locale, note)}</span> : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </FlowMore>
  );
}
