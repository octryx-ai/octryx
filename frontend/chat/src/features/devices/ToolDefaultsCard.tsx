import { useCallback, useEffect, useState, type ReactNode } from "react";

import { StatusLabel } from "../../layout/StatusLabel";
import { loadDeviceRunsPolicy, saveDeviceRunsPolicy } from "./devicesApi";
import {
  HARD_RULES_LINE,
  MAX_ALLOWED_TOOLS,
  TOOL_DEFAULT_ROWS,
  allowedToolProblem,
  changedCount,
  isChanged,
  readToolDefaults,
  showsAllowedTools,
  toolDefaultsErrorField,
  toolDefaultsErrorText,
  toolDefaultsPatch,
  type ToolDefaultRow,
  type ToolDefaults,
  type ToolDefaultsView,
} from "./toolDefaultsModel";
import { useDeviceSettingsText } from "./deviceSettingsText";
import "../settingsKit/settingsKit.css";
import "./devices.css";

type FieldProblem = { field: string; text: string } | null;

function useToolDefaults(projectId: string) {
  const [view, setView] = useState<ToolDefaultsView | null>(null);
  const [loadProblem, setLoadProblem] = useState<string | null>(null);
  const [problem, setProblem] = useState<FieldProblem>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setView(readToolDefaults(await loadDeviceRunsPolicy(projectId)));
      setLoadProblem(null);
    } catch {
      setLoadProblem("The tool defaults could not be loaded.");
    }
  }, [projectId]);
  useEffect(() => { void load(); }, [load]);

  /** Saves one change; true when the server took it. A refusal stands at the field it names. */
  const save = async (field: string, change: Partial<ToolDefaults>): Promise<boolean> => {
    setBusy(true);
    setProblem(null);
    setSaved(null);
    try {
      const next = readToolDefaults(await saveDeviceRunsPolicy(projectId, toolDefaultsPatch(change)));
      if (next) setView(next);
      setSaved(field);
      return true;
    } catch (error) {
      const at = toolDefaultsErrorField(error);
      setProblem({ field: at === "section" ? field : at, text: toolDefaultsErrorText(error) });
      return false;
    } finally {
      setBusy(false);
    }
  };
  const problemAt = (field: string) => (problem?.field === field ? problem.text : null);
  return { view, loadProblem, saved, busy, save, problemAt };
}

// Workspace settings › Coding tools & devices › "Tool defaults" (allow by default; blocking is an
// admin option): what a device session may do without a rule allowing it, one switch per key of
// `device_runs.tool_defaults`, saved through the device-runs PUT. Members see it read-only. An answer without
// `tool_defaults_effective` shows nothing.
export function ToolDefaultsCard({ projectId }: { projectId: string }) {
  const { t, say } = useDeviceSettingsText();
  const { view, loadProblem, saved, busy, save, problemAt } = useToolDefaults(projectId);
  if (!view) return loadProblem ? <p className="sk-err" role="alert">{say(loadProblem)}</p> : null;
  const editable = view.canEdit && view.policyValid;
  const effective = view.effective;
  const changed = changedCount(effective);
  const title = t("Tool defaults", "Werkzeugstandards");

  return (
    <section className="admin-panel__card" aria-label={title} data-testid="tool-defaults">
      <div className="admin-panel__section-header">
        <span>{title}</span>
        <StatusLabel label={changed ? t(`${changed} changed`, `${changed} geändert`) : t("All defaults", "Alles Standard")} tone="neutral"
          testId="tool-defaults-changed" />
      </div>
      <p className="sk-hint">
        {t("What device sessions and runs may do without a rule allowing it. By default everything is allowed and logged in the run and each switch blocks it instead; only a model outside the list is refused by default.",
          "Was Gerätesitzungen und Läufe ohne erlaubende Regel tun dürfen. Standardmässig ist alles erlaubt und wird im Lauf protokolliert; jeder Schalter blockiert es stattdessen. Nur ein Modell ausserhalb der Liste wird standardmässig abgelehnt.")}
        {!editable ? ` ${say("Only the Workspace's admins and owners change these settings.")}` : ""}
      </p>
      <div>
        {TOOL_DEFAULT_ROWS.map((row) => (
          <ToolDefaultSetting key={row.key} row={row} effective={effective} disabled={!editable || busy}
            error={problemAt(row.key)} saved={saved === row.key}
            onChange={(value) => void save(row.key, { [row.key]: value } as Partial<ToolDefaults>)}>
            {row.key === "unknown_tools" && showsAllowedTools(effective) ? (
              <AllowedToolsField tools={effective.allowed_tools} disabled={!editable} busy={busy} problem={problemAt("allowed_tools")}
                onSave={(tools) => save("allowed_tools", { allowed_tools: tools })} />
            ) : null}
          </ToolDefaultSetting>
        ))}
      </div>
      <p className="sk-hint" data-testid="tool-defaults-hard-rules">{say(HARD_RULES_LINE)}</p>
    </section>
  );
}

function ToolDefaultSetting({ row, effective, disabled, error, saved, onChange, children }: {
  row: ToolDefaultRow;
  effective: ToolDefaults;
  disabled: boolean;
  error: string | null;
  saved: boolean;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  const { t, say } = useDeviceSettingsText();
  const id = `tool-default-${row.key}`;
  const differs = isChanged(effective, row.key);
  return (
    <div className="device-setting tool-default" data-testid={id} data-changed={differs ? "true" : undefined}>
      <div className="tool-default__text">
        <label htmlFor={id}><b>{say(row.label)}</b></label>
        <p>{say(row.help)}</p>
        {error ? <p className="sk-err" role="alert">{say(error)}</p> : null}
        {saved && !error ? <p className="admin-panel__success" role="status">{t("Saved. It applies to the next tool call.",
          "Gespeichert. Es gilt ab dem nächsten Werkzeugaufruf.")}</p> : null}
        {children}
      </div>
      <div className="tool-default__control">
        {differs ? <StatusLabel label={t("Changed", "Geändert")} tone="neutral" testId={`${id}-changed`} />
          : <span className="sk-muted">{t("Default", "Standard")}</span>}
        <select id={id} className="admin-panel__input" value={effective[row.key]} disabled={disabled}
          aria-invalid={error ? true : undefined} onChange={(event) => onChange(event.target.value)}>
          {row.options.map((option, index) => (
            <option key={option.value} value={option.value}>{index === 0 ? `${say(option.label)} ${t("(default)", "(Standard)")}` : say(option.label)}</option>
          ))}
        </select>
      </div>
    </div>
  );
}

/** The tools that stay allowed while tools without a rule are denied: removable chips and an input. */
function AllowedToolsField({ tools, disabled, busy, problem, onSave }: {
  tools: string[];
  disabled: boolean;
  busy: boolean;
  problem: string | null;
  onSave: (tools: string[]) => Promise<boolean>;
}) {
  const { t, say } = useDeviceSettingsText();
  const [draft, setDraft] = useState("");
  const [typed, setTyped] = useState<string | null>(null);
  const add = async () => {
    const reason = allowedToolProblem(draft, tools);
    if (reason) {
      setTyped(reason);
      return;
    }
    if (await onSave([...tools, draft.trim()])) setDraft("");
  };
  const shown = typed ?? problem;

  return (
    <div className="tool-default__allowed" data-testid="allowed-tools">
      <b>{t("Still allowed", "Weiterhin erlaubt")}</b>
      <p>{t("Exact tool names, for example", "Genaue Werkzeugnamen, zum Beispiel")} <code>web.run</code> {t("or", "oder")}{" "}
        <code>mcp__server__tool</code>; {t("at most", "höchstens")} {MAX_ALLOWED_TOOLS}.</p>
      <div className="sk-chips">
        {tools.map((tool) => (
          <span key={tool} className="admin-policy-chip admin-policy-chip--secondary sk-chip-removable">
            <span className="device-mono">{tool}</span>
            {!disabled ? (
              <button type="button" className="sk-chip-remove" aria-label={t(`Remove ${tool}`, `${tool} entfernen`)} disabled={busy}
                onClick={() => void onSave(tools.filter((item) => item !== tool))}>×</button>
            ) : null}
          </span>
        ))}
        {tools.length === 0 ? <span className="sk-muted">{t("No tool: every tool without a rule is refused.",
          "Kein Werkzeug: Jedes Werkzeug ohne Regel wird abgelehnt.")}</span> : null}
      </div>
      {!disabled ? (
        <div className="sk-row tool-default__add">
          <input className="admin-users__toolbar-input" value={draft} placeholder="web.run" aria-label={t("Add an allowed tool", "Erlaubtes Werkzeug hinzufügen")}
            aria-invalid={shown ? true : undefined} data-testid="allowed-tools-input" disabled={busy || tools.length >= MAX_ALLOWED_TOOLS}
            onChange={(event) => { setDraft(event.target.value); setTyped(null); }}
            onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void add(); } }} />
          <button type="button" className="admin-panel__action-btn" disabled={busy || !draft.trim()}
            data-testid="allowed-tools-add" onClick={() => void add()}>{t("Add", "Hinzufügen")}</button>
        </div>
      ) : null}
      {shown ? <p className="sk-err" role="alert">{say(shown)}</p> : null}
    </div>
  );
}
