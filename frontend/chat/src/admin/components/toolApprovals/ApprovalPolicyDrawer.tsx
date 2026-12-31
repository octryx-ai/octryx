import { useId, useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { OptionCards } from "../../../features/settingsKit/SettingsKit";
import { EffectiveApprovals } from "./EffectiveApprovals";
import type { ApprovalPolicy, ToolInfo } from "./toolApprovalsModel";
import { emptyRuleText, policySummary, riskLabel, toolLabel, unattendedWarning } from "./toolApprovalsModel";
import { unattendedToolProblem } from "../../../features/securityControls/securityControlsModel";
import "../securityControls/securityControls.css";

function ToolPicker({ label, values, tools, onChange, testId, problemId }: {
  problemId?: string;
  label: string;
  values: string[];
  tools: ToolInfo[];
  onChange: (next: string[]) => void;
  testId: string;
}) {
  const locale = useLocale();
  const [pick, setPick] = useState("");
  const available = tools.filter((tool) => !values.includes(tool.name));
  return (
    <div className="admin-panel__field">
      <span>{label}</span>
      <div className="sk-chips" data-testid={testId}>
        {values.map((name) => (
          <span key={name} className="admin-policy-chip admin-policy-chip--secondary sk-chip-removable">
            <span>{toolLabel(name)}</span>
            <button type="button" className="sk-chip-remove" aria-label={t(locale, `Remove ${toolLabel(name)}`, `${toolLabel(name)} entfernen`)}
              onClick={() => onChange(values.filter((item) => item !== name))}>×</button>
          </span>
        ))}
        {values.length === 0 ? <span className="sk-muted">{t(locale, "None", "Keine")}</span> : null}
      </div>
      <div className="sk-row">
        <select className="admin-users__toolbar-select" value={pick} aria-label={`${label}: ${t(locale, "tool", "Werkzeug")}`} data-testid={`${testId}-select`}
          aria-invalid={problemId ? true : undefined} aria-describedby={problemId} onChange={(event) => setPick(event.target.value)}>
          <option value="">{t(locale, "Choose a tool", "Werkzeug auswählen")}</option>
          {available.map((tool) => <option key={tool.name} value={tool.name}>{toolLabel(tool.name)} · {riskLabel(tool.risk, locale)}</option>)}
        </select>
        <button type="button" className="admin-panel__action-btn" disabled={!pick} data-testid={`${testId}-add`}
          onClick={() => { onChange([...values, pick]); setPick(""); }}>{t(locale, "Add", "Hinzufügen")}</button>
      </div>
    </div>
  );
}

// Tools a run no person started may use to write without an approval: the platform default's alone. Any tool
// name or MCP capability key the server accepts can be typed; the known tools are suggested.
function UnattendedTools({ values, tools, onChange, problemId }: {
  values: string[]; tools: ToolInfo[]; onChange: (next: string[]) => void; problemId?: string;
}) {
  const locale = useLocale();
  const [name, setName] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const listId = useId();
  const inputId = useId();
  const add = () => {
    const why = unattendedToolProblem(name, values, locale);
    setProblem(why);
    if (why) return;
    onChange([...values, name.trim()]);
    setName("");
  };
  return (
    <div className="admin-panel__field" data-testid="approval-unattended">
      <label htmlFor={inputId}>{t(locale, "Unattended runs may use without approval", "Unbeaufsichtigte Läufe dürfen ohne Freigabe verwenden")}</label>
      <p className="sk-warn" role="note">{unattendedWarning(locale)}</p>
      <div className="sk-chips" data-testid="approval-unattended-list">
        {values.map((value) => (
          <span key={value} className="admin-policy-chip admin-policy-chip--secondary sk-chip-removable">
            <span>{toolLabel(value)}</span>
            <button type="button" className="sk-chip-remove" aria-label={t(locale, `Remove ${toolLabel(value)}`, `${toolLabel(value)} entfernen`)}
              onClick={() => onChange(values.filter((item) => item !== value))}>×</button>
          </span>
        ))}
        {values.length === 0 ? <span className="sk-muted">{emptyRuleText("unattended_allowed_tools", locale)}</span> : null}
      </div>
      <div className="sk-row">
        <input id={inputId} className="admin-panel__input sec-unattended__input" list={listId} value={name}
          placeholder={t(locale, "Tool name", "Werkzeugname")}
          data-testid="approval-unattended-input" autoComplete="off"
          aria-invalid={problemId || problem ? true : undefined} aria-describedby={problemId}
          onChange={(event) => { setName(event.target.value); setProblem(null); }}
          onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); add(); } }} />
        <datalist id={listId}>
          {tools.filter((tool) => !values.includes(tool.name)).map((tool) => (
            <option key={tool.name} value={tool.name}>{toolLabel(tool.name)} · {riskLabel(tool.risk, locale)}</option>
          ))}
        </datalist>
        <button type="button" className="admin-panel__action-btn" data-testid="approval-unattended-add" onClick={add}>{t(locale, "Add", "Hinzufügen")}</button>
      </div>
      {problem ? <p className="sk-err" role="alert">{problem}</p> : null}
    </div>
  );
}

// The editable rules: the risks that ask a person, then the tools that always or never ask.
function ApprovalPolicyFields({ workspace, draft, defaults, risks, tools, refusedField, onChange }: {
  workspace: boolean;
  draft: ApprovalPolicy;
  defaults: ApprovalPolicy;
  risks: string[];
  tools: ToolInfo[];
  refusedField: string | undefined;
  onChange: (next: ApprovalPolicy) => void;
}) {
  const locale = useLocale();
  const toggleRisk = (risk: string, on: boolean) =>
    onChange({ ...draft, require_for_risks: on ? [...draft.require_for_risks, risk] : draft.require_for_risks.filter((item) => item !== risk) });
  return (
    <>
      <div className="admin-panel__field">
        <span>{t(locale, "Ask a person for risk", "Eine Person fragen bei Risiko")}</span>
        <div className="sk-row" data-testid="approval-risks">
          {risks.map((risk) => {
            const inherited = workspace && defaults.require_for_risks.includes(risk);
            return (
              <label key={risk} className="admin-panel__checkbox">
                <input type="checkbox" checked={inherited || draft.require_for_risks.includes(risk)} disabled={inherited}
                  onChange={(event) => toggleRisk(risk, event.target.checked)} />
                {riskLabel(risk, locale)}{inherited ? t(locale, " (default)", " (Standard)") : ""}
              </label>
            );
          })}
        </div>
      </div>
      <ToolPicker label={t(locale, "Always ask for these tools", "Bei diesen Werkzeugen immer fragen")} values={draft.require_for_tools} tools={tools} testId="approval-always"
        problemId={workspace ? refusedField : undefined}
        onChange={(next) => onChange({ ...draft, require_for_tools: next })} />
      {/* A Workspace can only add: exemptions are the platform default's alone (settings review). */}
      {!workspace ? (
        <ToolPicker label={t(locale, "Never ask for these tools (they run their own approval)", "Bei diesen Werkzeugen nie fragen (sie haben eine eigene Freigabe)")}
          values={draft.exempt_tools} tools={tools}
          testId="approval-never" onChange={(next) => onChange({ ...draft, exempt_tools: next })} />
      ) : null}
      {!workspace ? (
        <UnattendedTools values={draft.unattended_allowed_tools ?? []} tools={tools} problemId={refusedField}
          onChange={(next) => onChange({ ...draft, unattended_allowed_tools: next })} />
      ) : null}
    </>
  );
}

// Tool approvals for the platform default or one Workspace: a Workspace inherits the default
// or adds to it; the default and the additions name the risks that ask a person, the tools that always ask and the
// tools that never ask (they run their own approval). The same drawer opens from Workspace → Rules.
export function ApprovalPolicyDrawer({ title, workspace, mode: initialMode, policy, defaults, risks, tools, busy, problem,
  toolRefused = false, onClose, onSave }: {
  title: string;
  /** The server refused a tool name: the field that takes names is marked. */
  toolRefused?: boolean;
  workspace: boolean;
  mode: "inherit" | "add";
  policy: ApprovalPolicy;
  defaults: ApprovalPolicy;
  risks: string[];
  tools: ToolInfo[];
  busy: boolean;
  problem: string | null;
  onClose: () => void;
  onSave: (mode: "inherit" | "add", policy: ApprovalPolicy) => void;
}) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [mode, setMode] = useState(initialMode);
  const [draft, setDraft] = useState(policy);
  const problemId = useId();
  const refusedField = toolRefused ? problemId : undefined;
  const editing = !workspace || mode === "add";

  return (
    <SettingsDrawer eyebrow={t(locale, "Tool approvals", "Werkzeugfreigaben")} title={title} size="detail" onClose={onClose}
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
            data-testid="approval-save" onClick={() => onSave(mode, workspace ? { ...draft, exempt_tools: [] } : draft)}>{t(locale, "Save", "Speichern")}</button>
        </>
      )}>
      <div className="sk-page" data-testid="approval-drawer">
        {workspace ? (
          <OptionCards name={`approval-mode-${title}`} label={t(locale, "Approvals for this Workspace", "Freigaben für diesen Arbeitsbereich")} value={mode} onChange={setMode}
            options={[
              { value: "inherit", title: t(locale, "Inherit platform default", "Plattformstandard erben"), desc: policySummary(defaults, locale) },
              { value: "add", title: t(locale, "Add to the default", "Standard ergänzen"),
                desc: t(locale, "Everything from the default, plus the rules below.", "Alles aus dem Standard, plus die Regeln unten.") },
            ]} />
        ) : null}
        {editing ? (
          <ApprovalPolicyFields workspace={workspace} draft={draft} defaults={defaults} risks={risks} tools={tools}
            refusedField={refusedField} onChange={setDraft} />
        ) : null}
        <EffectiveApprovals workspace={workspace} mode={mode} defaults={defaults} draft={draft} stored={policy} />
        <p className="sk-hint">
          {t(locale, "Approvers: set in", "Wer freigibt, legen Sie fest unter")} <button type="button" className="sk-link" onClick={() => openAdminTab("approvalRule")}>{t(locale, "Approval rule", "Freigaberegel")}</button>.
        </p>
        {problem ? <p id={problemId} className="sk-err" role="alert">{problem}</p> : null}
      </div>
    </SettingsDrawer>
  );
}
