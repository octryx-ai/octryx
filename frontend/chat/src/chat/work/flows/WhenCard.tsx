// The Start of a flow's line: what starts it besides its schedule. Who may change the flow adds a change (a type this
// Workspace can bind, optionally one source, a filter, a quiet window) or removes one; each save is checked by the
// server and shown in its words.
import { useEffect, useState } from "react";

import { readJson } from "../../chatApiClient";
import { FILTER_LABELS, readWhen, readWhenTypes, type When, whenBody, whenText, type WhenType } from "./whenModel";
import { flowPath, whenPath, whenTypesPath } from "./workFlowsModel";

const words = (error: { message?: string } | null | undefined, fallback: string) => error?.message || fallback;
const EMPTY: When = { type: "", source: "", filter: {}, quietMinutes: 0 };

export function WhenCard({ flowId, workspaceId, when, mayChange, loopThreshold = 3 }: {
  flowId: string; workspaceId: string; when: When[]; mayChange: boolean; loopThreshold?: number;
}) {
  const [types, setTypes] = useState<WhenType[]>([]);
  const [saved, setSaved] = useState<When[]>(when);
  const [draft, setDraft] = useState<When>(EMPTY);
  const [problem, setProblem] = useState("");
  const [loopLimit, setLoopLimit] = useState(loopThreshold);
  useEffect(() => {
    readJson(whenTypesPath(workspaceId)).then((payload) => setTypes(readWhenTypes(payload))).catch(() => setTypes([]));
  }, [workspaceId]);
  const save = (next: When[]) => {
    setProblem("");
    readJson(whenPath(flowId), { method: "PUT", body: JSON.stringify(whenBody(next)) })
      .then((payload) => { setSaved(readWhen((payload as { flow?: { when?: unknown } })?.flow?.when)); setDraft(EMPTY); })
      .catch((error) => setProblem(words(error, "The change was not saved.")));
  };
  const saveLoopLimit = () => {
    setProblem("");
    readJson(flowPath(flowId), { method: "PATCH", body: JSON.stringify({ loop_threshold: loopLimit }) })
      .catch((error) => setProblem(words(error, "The change was not saved.")));
  };
  const chosen = types.find((item) => item.type === draft.type);
  return (
    <div className="flow-editor__when" data-testid="flow-when">
      <strong>Start</strong>
      <span className="work-flows__hint">{saved.length ? "On its schedule, and when:" : "On its schedule or when started by hand."}</span>
      <ul className="flow-editor__when-list">
        {saved.map((item, index) => (
          <li key={`${item.type}-${index}`} data-testid="flow-when-item">
            {whenText(item, types)}
            {mayChange ? <button type="button" className="work-area__button" onClick={() => save(saved.filter((_, at) => at !== index))}>Remove</button> : null}
          </li>
        ))}
      </ul>
      {mayChange ? (
        <div className="flow-editor__when-add">
          <select className="admin-users__toolbar-select" aria-label="Start when" value={draft.type}
            onChange={(event) => setDraft({ ...EMPTY, type: event.target.value })}>
            <option value="">Also start when…</option>
            {types.map((item) => <option key={item.type} value={item.type}>{item.title}</option>)}
          </select>
          {chosen ? (
            <>
              {chosen.sources.length ? (
                <select className="admin-users__toolbar-select" aria-label="From" value={draft.source}
                  onChange={(event) => setDraft({ ...draft, source: event.target.value })}>
                  <option value="">Any source</option>
                  {chosen.sources.map((source) => <option key={source} value={source}>{source}</option>)}
                </select>
              ) : (
                <input className="admin-panel__input" aria-label="From" placeholder="Any system (e.g. jsm, servicenow)" value={draft.source}
                  onChange={(event) => setDraft({ ...draft, source: event.target.value.trim() })} />
              )}
              {chosen.filterable.map((name) => (
                <input key={name} className="admin-panel__input" aria-label={FILTER_LABELS[name] ?? name} placeholder={FILTER_LABELS[name] ?? name}
                  value={draft.filter[name] ?? ""} onChange={(event) => setDraft({ ...draft, filter: { ...draft.filter, [name]: event.target.value } })} />
              ))}
              <input className="admin-panel__input" type="number" min={0} max={1440} aria-label="Quiet minutes" value={draft.quietMinutes}
                onChange={(event) => setDraft({ ...draft, quietMinutes: Math.max(0, Number(event.target.value) || 0) })} />
              <button type="button" className="work-area__button work-area__button--primary"
                onClick={() => save([...saved, { ...draft, filter: Object.fromEntries(Object.entries(draft.filter).filter(([, value]) => value.trim())) }])}>
                Add
              </button>
            </>
          ) : null}
        </div>
      ) : null}
      {saved.length && mayChange ? (
        <div className="flow-editor__when-add" data-testid="flow-loop-limit">
          <span className="work-flows__hint">Pauses after this many starts on one item in a day:</span>
          <input className="admin-panel__input" type="number" min={3} max={100} aria-label="Starts on one item per day"
            value={loopLimit} onChange={(event) => setLoopLimit(Math.max(3, Number(event.target.value) || 3))} />
          <button type="button" className="work-area__button" onClick={saveLoopLimit}>Save</button>
        </div>
      ) : null}
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </div>
  );
}
