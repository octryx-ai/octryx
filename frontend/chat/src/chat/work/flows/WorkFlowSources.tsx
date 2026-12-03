// Work › Flows › Sources: what this Workspace's flows may read from. A Workspace admin connects a source with its one
// setting (a Jira project, a ServiceNow table) or disconnects it; everyone else sees which ones are connected.
import { useState } from "react";

import { readJson } from "../../chatApiClient";
import { SOURCE_SETTING, settingText, sourcesPath, type FlowSource } from "./workFlowsModel";

const words = (error: { message?: string } | null | undefined, fallback: string) => error?.message || fallback;

function SourceRow({ source, workspaceId, mayConnect, onChanged }: {
  source: FlowSource; workspaceId: string; mayConnect: boolean; onChanged: () => void;
}) {
  const setting = SOURCE_SETTING[source.key];
  const [value, setValue] = useState("");
  const [problem, setProblem] = useState("");
  const send = (body: Record<string, unknown>) => {
    setProblem("");
    readJson(sourcesPath(workspaceId), { method: "PUT", body: JSON.stringify(body) }).then(onChanged)
      .catch((error) => setProblem(words(error, "The source was not changed.")));
  };
  return (
    <li className="work-flows__source" data-testid="work-flows-source">
      <span>{source.bound ? settingText(source) : source.title}</span>
      <span className="work-flows__hint">
        {source.builtIn ? "Built in · for a flow that starts on a change" : source.bound ? "Connected" : "Not connected"}
        {source.external ? " · customer content" : ""}
        {source.available ? "" : " · its plugin is no longer on here"}
      </span>
      {mayConnect && source.bound && !source.builtIn ? (
        <button type="button" className="work-area__button" onClick={() => send({ source: source.key, bound: false })}>Disconnect</button>
      ) : null}
      {mayConnect && !source.bound && source.available ? (
        <span className="work-flows__picker">
          {setting ? (
            <input className="admin-panel__input" aria-label={setting.label} placeholder={setting.placeholder} value={value}
              onChange={(event) => setValue(event.target.value)} />
          ) : null}
          <button type="button" className="work-area__button" disabled={Boolean(setting) && !value.trim()}
            onClick={() => send({ source: source.key, bound: true, settings: setting ? { [setting.field]: value.trim() } : {} })}>
            Connect
          </button>
        </span>
      ) : null}
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </li>
  );
}

export function WorkFlowSources({ sources, mayConnect, workspaceId, onChanged }: {
  sources: FlowSource[]; mayConnect: boolean; workspaceId: string; onChanged: () => void;
}) {
  if (!sources.length) return null;
  return (
    <section className="work-flows__sources" aria-label="Sources" data-testid="work-flows-sources">
      <h2>Sources</h2>
      <ul>
        {sources.map((source) => (
          <SourceRow key={source.key} source={source} workspaceId={workspaceId} mayConnect={mayConnect} onChanged={onChanged} />
        ))}
      </ul>
    </section>
  );
}
