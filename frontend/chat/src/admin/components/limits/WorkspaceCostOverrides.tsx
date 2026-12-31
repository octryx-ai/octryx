import { useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import {
  REQUEST_COST_CAP,
  SESSION_COST_CAP,
  buildWorkspaceCostCapsPayload,
  costCapInheritFromScope,
} from "../runtimeTab/workspaceCostCapsSave";
import type { CostCapInherit, CostCapKey } from "../runtimeTab/workspaceCostCapsSave";

const SETTINGS = "/admin/chat/api/panel/runtime-settings";
const CAPS: readonly [CostCapKey, string, string][] = [
  [SESSION_COST_CAP, "Per session", "Pro Sitzung"], [REQUEST_COST_CAP, "Per request", "Pro Anfrage"],
];

type Settings = {
  agent_session_cost_limit_usd?: number; agent_request_cost_limit_usd?: number;
  cost_limit_scope?: { session_source?: string; request_source?: string };
};

// The chosen Workspace's caps as edited, with loading and saving.
function useWorkspaceCostCaps(onSaved: () => void) {
  const locale = useLocale();
  const [workspaceId, setWorkspaceId] = useState("");
  const [values, setValues] = useState<Record<CostCapKey, string>>({ [SESSION_COST_CAP]: "", [REQUEST_COST_CAP]: "" });
  const [inherit, setInherit] = useState<CostCapInherit>({ [SESSION_COST_CAP]: true, [REQUEST_COST_CAP]: true });
  const [message, setMessage] = useState<{ error: boolean; text: string } | null>(null);
  const url = (id: string) => `${SETTINGS}?project_id=${encodeURIComponent(id)}`;

  const apply = (settings: Settings) => {
    setInherit(costCapInheritFromScope(settings.cost_limit_scope));
    setValues({
      [SESSION_COST_CAP]: String(settings.agent_session_cost_limit_usd ?? ""),
      [REQUEST_COST_CAP]: String(settings.agent_request_cost_limit_usd ?? ""),
    });
  };

  const choose = async (id: string) => {
    setWorkspaceId(id);
    setMessage(null);
    if (!id) return;
    try {
      apply(await readJson<Settings>(url(id)));
    } catch {
      setMessage({ error: true, text: text(locale, "The Workspace's caps could not be loaded.", "Die Kostengrenzen des Workspace konnten nicht geladen werden.") });
    }
  };

  const save = async () => {
    const built = buildWorkspaceCostCapsPayload(values, inherit);
    if ("error" in built) {
      setMessage({ error: true, text: text(locale, built.error,
        "Geben Sie eine Grenze ein (0 schaltet sie für diesen Workspace aus) oder wählen Sie „Plattformwert übernehmen“.") });
      return;
    }
    try {
      apply(await readJson<Settings>(url(workspaceId), { method: "PUT", body: JSON.stringify(built.payload) }));
      setMessage({ error: false, text: text(locale, "Saved: this Workspace's cost caps.", "Gespeichert: die Kostengrenzen dieses Workspace.") });
      onSaved();
    } catch (failure) {
      const cause = failure instanceof Error ? failure.message : text(locale, "refused", "abgelehnt");
      setMessage({ error: true, text: text(locale, `Not saved: ${cause}.`, `Nicht gespeichert: ${cause}.`) });
    }
  };

  const setValue = (cap: CostCapKey, value: string) => setValues((current) => ({ ...current, [cap]: value }));
  const setInherited = (cap: CostCapKey, inherited: boolean) => setInherit((current) => ({ ...current, [cap]: inherited }));

  return { workspaceId, values, inherit, message, choose, save, setValue, setInherited };
}

function CostCapField({ label, value, inherited, onValue, onInherited }: {
  label: string;
  value: string;
  inherited: boolean;
  onValue: (value: string) => void;
  onInherited: (inherited: boolean) => void;
}) {
  const locale = useLocale();
  return (
    <div className="limits__form">
      <label className="admin-panel__field">
        <span>{label} (USD)</span>
        <input inputMode="decimal" value={inherited ? "" : value} disabled={inherited}
          onChange={(event) => onValue(event.target.value)} />
      </label>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={inherited}
          onChange={(event) => onInherited(event.target.checked)} />
        {text(locale, "Inherit platform value", "Plattformwert übernehmen")}
      </label>
    </div>
  );
}

// A Workspace's cost-cap overrides (until the Workspace Models/Budget section owns them): each cap
// is an override or "Inherit platform value"; an empty override is refused, never saved as "no limit".
export function WorkspaceCostOverrides({ workspaces, onSaved }: { workspaces: { id: string; name: string }[]; onSaved: () => void }) {
  const locale = useLocale();
  const { workspaceId, values, inherit, message, choose, save, setValue, setInherited } = useWorkspaceCostCaps(onSaved);

  return (
    <div className="admin-panel__card" data-testid="workspace-cost-overrides">
      <div className="admin-panel__section-header"><span>{text(locale, "Workspace cost caps", "Kostengrenzen pro Workspace")}</span></div>
      <label className="admin-panel__field">
        <span>Workspace</span>
        <select value={workspaceId} onChange={(event) => void choose(event.target.value)}>
          <option value="">{text(locale, "Choose a Workspace", "Workspace wählen")}</option>
          {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      {workspaceId ? (
        <div className="admin-panel__form-grid">
          {CAPS.map(([cap, english, german]) => (
            <CostCapField key={cap} label={text(locale, english, german)} value={values[cap]} inherited={inherit[cap]}
              onValue={(value) => setValue(cap, value)} onInherited={(inherited) => setInherited(cap, inherited)} />
          ))}
        </div>
      ) : null}
      {message ? (
        <p className={message.error ? "admin-panel__error" : "admin-panel__success"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      ) : null}
      {workspaceId ? (
        <div className="model-catalog__row-group">
          <button type="button" className="admin-panel__action-btn" onClick={() => void save()}>{text(locale, "Save Workspace caps", "Kostengrenzen speichern")}</button>
        </div>
      ) : null}
    </div>
  );
}
