// Work › Flows: the Workspace's recurring briefs, each one workflow with its schedule. A person makes one from the
// daily-brief template (optionally posting to a Teams channel), runs it now, pauses it, changes when it runs, opens a
// run's brief or removes it; every refusal shows in the server's words.
import { useCallback, useEffect, useState } from "react";

import { TimeText } from "../../../admin/utils/TimeText";
import { readJson } from "../../chatApiClient";
import { chatSessionHref } from "../../workflowRun/workflowRunModel";
import { WorkFlowBrief } from "./WorkFlowBrief";
import { BIND_HINT, WorkFlowTargets } from "./WorkFlowTargets";
import {
  briefAddress, browserZone, costLine, cronFromPicked, FLOWS_PATH, flowPath, flowsPath, pickedFromCron, postTargetsPath,
  readFlows, readMayAuthor, readPostTargets, readSources, pausedText, runWord, scheduleText, settingsPath, settingText,
  sourcesPath, type Days, type Flow, type FlowSource, type FlowSources, type Picked, type PostTarget,
} from "./workFlowsModel";
import { FlowEditor } from "./FlowEditor";
import { lastTriggerText } from "./whenModel";
import { GenerateFlow } from "./GenerateFlow";
import { WorkFlowSources } from "./WorkFlowSources";

const words = (error: { detail?: unknown; message?: string } | null | undefined, fallback: string) =>
  (typeof error?.detail === "string" && error.detail) || error?.message || fallback;

function SchedulePicker({ picked, onChange }: { picked: Picked; onChange: (next: Picked) => void }) {
  return (
    <span className="work-flows__picker">
      <select className="admin-users__toolbar-select" aria-label="Days" value={picked.days} onChange={(event) => onChange({ ...picked, days: event.target.value as Days })}>
        <option value="weekdays">Mon–Fri</option>
        <option value="every_day">Every day</option>
      </select>
      <input className="admin-panel__input" aria-label="Time" type="time" value={picked.time} onChange={(event) => onChange({ ...picked, time: event.target.value })} />
      <input className="admin-panel__input" aria-label="Time zone" value={picked.timezone} placeholder="Europe/Zurich"
        onChange={(event) => onChange({ ...picked, timezone: event.target.value })} />
    </span>
  );
}

const NEW_NAME = "Team daily";
const newPicked = (): Picked => ({ days: "weekdays", time: "08:00", timezone: browserZone() });

function NewFlow({ workspaceId, sources, targets, onMade }: {
  workspaceId: string; sources: FlowSource[]; targets: PostTarget[]; onMade: () => void;
}) {
  const [name, setName] = useState(NEW_NAME);
  const [postTo, setPostTo] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [picked, setPicked] = useState<Picked>(newPicked);
  const [approval, setApproval] = useState(true);
  const [problem, setProblem] = useState("");
  if (!sources.length) {
    return <p className="work-flows__hint" data-testid="work-flows-no-source">No source is connected to this Workspace yet: a flow reads from a source such as Jira or ServiceNow, which a Workspace admin connects.</p>;
  }
  const unseen = Boolean(postTo) && !approval && chosen.some((key) => sources.find((source) => source.key === key)?.external);
  const make = () => {
    setProblem("");
    readJson(FLOWS_PATH, { method: "POST", body: JSON.stringify({
      workspace_id: workspaceId, name, template: "daily_brief", schedule: cronFromPicked(picked),
      params: { approval, sources: chosen.map((key, index) => ({ step: `source_${index + 1}`,
        title: sources.find((source) => source.key === key)?.title ?? key, source: key })),
        ...(postTo ? { post: { target: postTo } } : {}) },
    }) }).then(() => {
      // Made: the form starts over, so the next flow never inherits this one's choices.
      setName(NEW_NAME); setPostTo(""); setChosen([]); setPicked(newPicked()); setApproval(true);
      onMade();
    }).catch((error) => setProblem(words(error, "The flow was not made.")));
  };
  return (
    <section className="work-flows__new" aria-label="New flow" data-testid="work-flows-new">
      <h2>New daily brief</h2>
      <input className="admin-panel__input" aria-label="Name" value={name} onChange={(event) => setName(event.target.value)} />
      <fieldset><legend>Read from</legend>
        {sources.map(({ key, ...source }) => (
          <label key={key} className="admin-panel__checkbox"><input type="checkbox" checked={chosen.includes(key)}
            onChange={() => setChosen((current) => current.includes(key) ? current.filter((item) => item !== key) : [...current, key])} />
          {settingText({ key, ...source })}</label>
        ))}
      </fieldset>
      <SchedulePicker picked={picked} onChange={setPicked} />
      <label className="admin-panel__checkbox"><input type="checkbox" checked={approval} onChange={() => setApproval(!approval)} />Ask me before it is used</label>
      <label>Post to{" "}
        <select className="admin-users__toolbar-select" aria-label="Post to" value={postTo} onChange={(event) => setPostTo(event.target.value)}>
          <option value="">Only here in Octryx</option>
          {targets.map((target) => <option key={target.id} value={target.id}>{target.name}{target.own ? "" : " (a teammate's: an admin approves)"}</option>)}
        </select>
      </label>
      {!targets.length ? <p className="work-flows__hint">{BIND_HINT}</p> : null}
      {unseen ? <p className="work-flows__problem" data-testid="work-flows-needs-approval">Customer content is seen by a person before it is posted: keep “Ask me before it is used”.</p> : null}
      <button type="button" className="work-area__button work-area__button--primary" disabled={!chosen.length || !name.trim() || unseen} onClick={make}>
        Make the flow
      </button>
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </section>
  );
}

function FlowRow({ flow, workspaceId, onChanged, onOpen }: {
  flow: Flow; workspaceId: string; onChanged: () => void; onOpen: (runId: string) => void;
}) {
  const [problem, setProblem] = useState("");
  const [opened, setOpened] = useState(false);
  const [editing, setEditing] = useState<Picked | null>(null);
  const [removing, setRemoving] = useState(false);
  const act = (tail: string, init: RequestInit, fallback: string) => {
    setProblem("");
    readJson(flowPath(flow.id, tail), init).then(onChanged).catch((error) => setProblem(words(error, fallback)));
  };
  const patch = (body: Record<string, unknown>) =>
    act("", { method: "PATCH", body: JSON.stringify(body) }, "The flow was not changed.");
  return (
    <article className="work-flows__row" data-testid="work-flows-row">
      <strong>{flow.name}</strong>
      <span data-testid="work-flows-state">{flow.active ? scheduleText(flow.schedule) : pausedText(flow)}</span>
      {flow.active && flow.nextRunAt ? <span>Next: <TimeText value={flow.nextRunAt} /></span> : null}
      <span data-testid="work-flows-cost">{costLine(flow)}</span>
      <span>{flow.runs[0] ? `Last run: ${runWord(flow.runs[0])}` : "No run yet"}</span>
      {flow.lastTrigger ? <span data-testid="work-flows-trigger">{lastTriggerText(flow.lastTrigger)}</span> : null}
      {flow.runs[0] ? <button type="button" className="work-area__button" onClick={() => onOpen(flow.runs[0].id)}>Open the last brief</button> : null}
      {flow.runs[0]?.sessionId ? (
        <a className="work-area__button" data-testid="work-flows-run-link" href={chatSessionHref(flow.runs[0].sessionId)}>
          {flow.runs[0].status === "waiting" ? "Open the decision" : "Open the run"}
        </a>
      ) : null}
      <div className="work-flows__actions">
        <button type="button" className="work-area__button" onClick={() => setOpened(!opened)}>
          {opened ? "Close" : flow.mayChange ? "Edit blocks" : "Show blocks"}
        </button>
        {flow.mayRun ? <button type="button" className="work-area__button" onClick={() => act("/run", { method: "POST" }, "The flow did not start.")}>Run now</button> : null}
        {flow.mayChange ? (
          <>
            <button type="button" className="work-area__button" onClick={() => patch({ active: !flow.active })}>{flow.active ? "Pause" : "Resume"}</button>
            <button type="button" className="work-area__button"
              onClick={() => setEditing(pickedFromCron(flow.schedule) ?? newPicked())}>
              Change when
            </button>
            <label className="admin-panel__checkbox"><input type="checkbox" checked={flow.othersMayRun}
              onChange={() => patch({ others_may_run: !flow.othersMayRun })} />Others may run it now</label>
            {removing ? (
              <>
                <button type="button" className="work-area__button work-area__button--danger" data-testid="work-flows-remove-confirm"
                  onClick={() => act("", { method: "DELETE" }, "The flow was not removed.")}>Remove it</button>
                <button type="button" className="work-area__button" onClick={() => setRemoving(false)}>Keep it</button>
              </>
            ) : <button type="button" className="work-area__button" onClick={() => setRemoving(true)}>Remove</button>}
          </>
        ) : null}
      </div>
      {editing ? (
        <div className="work-flows__edit">
          <SchedulePicker picked={editing} onChange={setEditing} />
          <button type="button" className="work-area__button work-area__button--primary"
            onClick={() => { patch({ schedule: cronFromPicked(editing) }); setEditing(null); }}>Save</button>
        </div>
      ) : null}
      {opened ? <FlowEditor flowId={flow.id} workspaceId={workspaceId} onDone={onChanged} when={flow.when} loopThreshold={flow.loopThreshold} /> : null}
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </article>
  );
}

export function WorkFlowsPage({ workspaceId, reloadKey }: { workspaceId: string; reloadKey?: string | number }) {
  const [flows, setFlows] = useState<Flow[] | null>(null);
  const [sources, setSources] = useState<FlowSources>({ sources: [], mayConnect: false });
  const [targets, setTargets] = useState<PostTarget[]>([]);
  const [problem, setProblem] = useState("");
  const [open, setOpen] = useState(() => briefAddress(globalThis.location?.search ?? ""));
  // Only an explicit "no" hides the form; the server still refuses a person who may not author.
  const [mayAuthor, setMayAuthor] = useState(true);
  const load = useCallback(() => {
    readJson(flowsPath(workspaceId)).then((payload) => setFlows(readFlows(payload)))
      .catch((error) => { setFlows([]); setProblem(words(error, "The flows could not be loaded.")); });
    readJson(sourcesPath(workspaceId)).then((payload) => setSources(readSources(payload))).catch(() => setSources({ sources: [], mayConnect: false }));
    readJson(postTargetsPath(workspaceId)).then((payload) => setTargets(readPostTargets(payload))).catch(() => setTargets([]));
    readJson(settingsPath(workspaceId)).then((payload) => setMayAuthor(readMayAuthor(payload))).catch(() => setMayAuthor(true));
  }, [workspaceId]);
  useEffect(() => { load(); }, [load, reloadKey]);
  if (open) return <WorkFlowBrief flowId={open.flowId} runId={open.runId} onClose={() => setOpen(null)} />;
  return (
    <div className="work-flows" data-testid="work-flows">
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
      {flows === null ? <p className="work-flows__hint">Loading the flows…</p> : null}
      {flows?.length === 0 && !problem ? <p className="work-flows__hint">No flow yet in this Workspace.</p> : null}
      {flows?.map((flow) => <FlowRow key={flow.id} flow={flow} workspaceId={workspaceId} onChanged={load}
        onOpen={(runId) => setOpen({ flowId: flow.id, runId })} />)}
      {mayAuthor ? (
        <>
          <GenerateFlow workspaceId={workspaceId} onMade={load} />
          <NewFlow workspaceId={workspaceId} sources={sources.sources.filter((source) => source.bound && source.available && !source.builtIn)} targets={targets} onMade={load} />
        </>
      ) : <p className="work-flows__hint" data-testid="work-flows-not-author">You can see this Workspace's flows; making one is not open to you here.</p>}
      <WorkFlowSources sources={sources.sources} mayConnect={sources.mayConnect} workspaceId={workspaceId} onChanged={load} />
      <WorkFlowTargets targets={targets} onChanged={load} />
    </div>
  );
}

