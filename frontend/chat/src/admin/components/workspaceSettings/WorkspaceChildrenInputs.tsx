import { useCallback, useEffect, useState } from "react";

import { readJson } from "../../../features/format/adminPanelHelpers";
import {
  CHILDREN_FIELDS,
  childrenDefaultsText,
  childrenValue,
  readChildrenSettings,
  type ChildrenField,
  type ChildrenSettings,
} from "./childrenSettingsModel";
import { settingsErrorText } from "../../../features/workspaceSettings/workspaceSettingsModel";

const asText = (settings: ChildrenSettings): Record<ChildrenField, string> =>
  Object.fromEntries(CHILDREN_FIELDS.map(({ key }) => [key, settings[key] === null ? "" : String(settings[key])])) as
    Record<ChildrenField, string>;

// Workspace → Rules → Child sessions: how many children run at once, how many one session may start, their budgets.
export function WorkspaceChildrenInputs({ projectId }: { projectId: string }) {
  const path = `/api/v1/admin/workspaces/${encodeURIComponent(projectId)}/children`;
  const [settings, setSettings] = useState<ChildrenSettings | null>(null);
  const [draft, setDraft] = useState<Record<ChildrenField, string> | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = (answer: unknown) => {
    const read = readChildrenSettings(answer);
    if (!read) return;
    setSettings(read);
    setDraft(asText(read));
  };
  const load = useCallback(async () => {
    try {
      apply(await readJson<unknown>(path));
    } catch {
      setMessage({ ok: false, text: "The child session settings could not be loaded." });
    }
  }, [path]);
  useEffect(() => { void load(); }, [load]);

  if (!draft || !settings) return message ? <p className="sk-err" role="alert">{message.text}</p> : <span className="sk-muted">Loading…</span>;
  const values = Object.fromEntries(CHILDREN_FIELDS.map(({ key, whole }) => [key, childrenValue(draft[key], whole)])) as
    Record<ChildrenField, number | null | "invalid">;
  const invalid = Object.values(values).includes("invalid");
  const changed = JSON.stringify(draft) !== JSON.stringify(asText(settings));
  const save = async () => {
    setBusy(true);
    setMessage(null);
    try {
      apply(await readJson<unknown>(path, { method: "PUT", body: JSON.stringify(values) }));
      setMessage({ ok: true, text: "Child session settings saved." });
    } catch (error) {
      setMessage({ ok: false, text: settingsErrorText(error) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="sk-page" data-testid="workspace-children">
      <div className="sk-row">
        {CHILDREN_FIELDS.map(({ key, label }) => (
          <input key={key} className="admin-users__toolbar-input sk-num" inputMode="decimal" value={draft[key]} aria-label={label} title={label}
            data-testid={`children-${key}`} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
        ))}
        <button type="button" className="admin-panel__action-btn" data-testid="children-save" disabled={busy || invalid || !changed}
          onClick={() => void save()}>Save</button>
      </div>
      <div className="sk-sub">at once · in all per session · default budget · maximum budget — {childrenDefaultsText(settings)}</div>
      {settings.serverRunnersOff ? (
        <p className="sk-err" role="status" data-testid="children-runners-off">Server runners are off for this Workspace: child sessions cannot start.</p>
      ) : null}
      {invalid ? <p className="sk-err" role="alert">Enter a positive number (whole for the counts), or leave the field empty.</p> : null}
      {message ? <p className={message.ok ? "admin-panel__success" : "sk-err"} role={message.ok ? "status" : "alert"}>{message.text}</p> : null}
    </div>
  );
}
