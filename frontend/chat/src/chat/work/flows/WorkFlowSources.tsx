// Work › Flows › Sources: what this Workspace's flows may read from. A Workspace admin connects a source with its one
// setting (a source project, a source table) or disconnects it; everyone else sees which ones are connected.
import { useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { ConfirmAction } from "./ConfirmAction";
import { localSources } from "./flowLabels";
import { FlowField, FlowSection } from "./FlowSection";
import { failure, message, say, useFlowText, type Message } from "./flowText";
import { SOURCE_SETTING, settingText, sourcesPath, type FlowSource } from "./workFlowsModel";

const NOT_CHANGED = message("The source was not changed.", "Die Quelle wurde nicht geändert.");

function SourceRow({ source, workspaceId, mayConnect, onChanged }: {
  source: FlowSource; workspaceId: string; mayConnect: boolean; onChanged: () => void;
}) {
  const { locale, t } = useFlowText();
  const setting = SOURCE_SETTING[source.key];
  const label = setting ? t(setting.label, setting.labelDe) : "";
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Message | null>(null);
  const send = (body: Record<string, unknown>) => {
    if (busy || !mayConnect) return;
    setProblem(null);
    setBusy(true);
    readJson(sourcesPath(workspaceId), { method: "PUT", body: JSON.stringify(body) }).then(onChanged)
      .catch((error) => setProblem(failure(error, NOT_CHANGED))).finally(() => setBusy(false));
  };
  const state = source.builtIn ? t("Built in · for a flow that starts on a change", "Eingebaut · für einen Flow, der bei einer Änderung startet")
    : source.bound ? t("Connected", "Verbunden") : t("Not connected", "Nicht verbunden");
  return (
    <li className="work-flows__source" data-testid="work-flows-source">
      <span className="work-flows__name">{source.bound ? settingText(source) : source.title}</span>
      <span className="work-flows__hint">
        {state}
        {source.external ? t(" · customer content", " · Kundeninhalte") : ""}
        {source.available ? "" : t(" · its plugin is no longer on here", " · das zugehörige Plugin ist hier nicht mehr aktiv")}
      </span>
      {mayConnect && source.bound && !source.builtIn ? (
        <ConfirmAction busy={busy} label={t("Disconnect", "Trennen")} describe={t(`Disconnect ${source.title}`, `${source.title} trennen`)}
          question={t(`Disconnect ${source.title}? This Workspace's flows can no longer read from it until it is connected again.`,
            `${source.title} trennen? Die Flows dieses Workspace können nicht mehr daraus lesen, bis die Quelle wieder verbunden ist.`)}
          confirm={t("Disconnect source", "Quelle trennen")} keep={t("Keep connected", "Verbunden lassen")}
          confirmTestId="work-flows-disconnect-confirm" onConfirm={() => send({ source: source.key, bound: false })} />
      ) : null}
      {mayConnect && !source.bound && source.available ? (
        <div className="work-flows__picker">
          {setting ? (
            <FlowField label={label}>
              <input className="admin-panel__input" aria-label={label} placeholder={setting.placeholder} value={value}
                onChange={(event) => setValue(event.target.value)} />
            </FlowField>
          ) : null}
          <button type="button" className="work-area__button" disabled={busy || (Boolean(setting) && !value.trim())}
            onClick={() => send({ source: source.key, bound: true, settings: setting ? { [setting.field]: value.trim() } : {} })}>
            {t("Connect", "Verbinden")}
          </button>
        </div>
      ) : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </li>
  );
}

export function WorkFlowSources({ sources, mayConnect, workspaceId, onChanged, suggested = false }: {
  sources: FlowSource[]; mayConnect: boolean; workspaceId: string; onChanged: () => void; suggested?: boolean;
}) {
  const { locale, t } = useFlowText();
  if (!sources.length) return null;
  const connected = sources.filter((source) => source.bound && !source.builtIn).length;
  return (
    <FlowSection title={t("Sources", "Quellen")} testId="work-flows-sources" suggested={suggested}
      hint={connected ? t(`Connected: ${connected}`, `Verbunden: ${connected}`) : t("None connected", "Keine verbunden")}>
      <ul className="work-flows__sources">
        {localSources(sources, locale).map((source) => (
          <SourceRow key={source.key} source={source} workspaceId={workspaceId} mayConnect={mayConnect} onChanged={onChanged} />
        ))}
      </ul>
    </FlowSection>
  );
}
