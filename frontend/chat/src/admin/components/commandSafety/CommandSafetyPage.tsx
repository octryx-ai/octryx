import { useCallback, useEffect, useState } from "react";

import { readJson } from "../../../features/format/adminPanelHelpers";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { OptionCards, ToggleRow } from "../../../features/settingsKit/SettingsKit";
import "../../../features/settingsKit/settingsKit.css";
import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { ChangeSummary } from "../settingChanges/ChangeSummary";
import { CommandSafetyGateForm } from "./CommandSafetyGateForm";
import { CommandWorkspaces } from "./CommandWorkspaces";
import { GateProblems } from "./GateProblems";
import { commandSafetyChanges, gateChanges } from "./commandSafetyChanges";
import type { CommandSafety, GateSettings, GuardRule, WorkspaceRow } from "./commandSafetyModel";
import { gateIssues, gatePayload, readCommandSafety, readGate, saveErrorText } from "./commandSafetyModel";

const PATH = "/api/v1/admin/command-safety";

type GuardRuleKey = "guardRules" | "customGuardRules";

// The stored gate and the draft being edited; `apply` takes a server answer into both.
function useCommandSafety() {
  const [saved, setSaved] = useState<CommandSafety | null>(null);
  const [draft, setDraft] = useState<CommandSafety | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const apply = (answer: unknown) => {
    const read = readCommandSafety(answer);
    setSaved(read);
    setDraft(read);
  };
  const load = useCallback(async () => {
    try {
      apply(await readJson<unknown>(PATH));
    } catch (error) {
      setProblem((error as { status?: number }).status === 403
        ? t(getLocale(), "Only platform admins can see command safety.", "Nur Plattform-Admins können die Befehlssicherheit sehen.")
        : t(getLocale(), "Command safety could not be loaded.", "Die Befehlssicherheit konnte nicht geladen werden."));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  return { saved, draft, setDraft, problem, apply, load };
}

function GuardRulesCard({ draft, busy, onToggle }: {
  draft: CommandSafety;
  busy: boolean;
  onToggle: (key: GuardRuleKey, rule: GuardRule, enabled: boolean) => void;
}) {
  const locale = useLocale();
  const title = t(locale, "Agent guard rules", "Schutzregeln für Agenten");
  const locked = t(locale, "Locked by the platform; it cannot be switched here.", "Von der Plattform gesperrt; hier nicht umschaltbar.");
  return (
    <section className="admin-panel__card" aria-label={title}>
      <div className="admin-panel__section-header"><span>{title}</span><span className="sk-muted">{t(locale, "checked before each tool call",
        "vor jedem Werkzeugaufruf geprüft")}</span></div>
      {[...draft.guardRules.map((rule) => ["guardRules", rule] as const), ...draft.customGuardRules.map((rule) => ["customGuardRules", rule] as const)]
        .map(([key, rule]) => (
          <ToggleRow key={`${key}:${rule.id}`} title={rule.label} on={rule.enabled}
            sub={[rule.description, rule.locked ? locked : ""].filter(Boolean).join(" ") || undefined}
            disabled={busy || rule.locked} testId={`command-guard-${rule.id}`} onChange={(enabled) => onToggle(key, rule, enabled)} />
        ))}
    </section>
  );
}

// Settings → Security → "Command safety": every shell, kubectl and script command an agent wants
// to run is checked; the strictest check wins. One page, one save; each Workspace inherits or overrides with the same
// form.
export function CommandSafetyPage() {
  const locale = useLocale();
  const { saved, draft, setDraft, problem, apply, load } = useCommandSafety();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<WorkspaceRow | null>(null);

  if (problem) return <p className="sk-err" role="alert">{problem}</p>;
  if (!draft || !saved) return <p className="sk-hint" role="status">{t(locale, "Loading command safety…", "Befehlssicherheit wird geladen…")}</p>;

  const issues = gateIssues(draft, locale);
  const changed = JSON.stringify(draft) !== JSON.stringify(saved);
  const setRules = (key: GuardRuleKey, rule: GuardRule, enabled: boolean) =>
    setDraft({ ...draft, [key]: draft[key].map((item) => (item.id === rule.id ? { ...item, enabled } : item)) });
  const save = async () => {
    setBusy(true);
    setMessage(null);
    try {
      apply(await readJson<unknown>(PATH, { method: "PUT", body: JSON.stringify(gatePayload(draft, draft.guardRules, draft.customGuardRules)) }));
      setMessage({ ok: true, text: t(getLocale(), "Command safety saved.", "Befehlssicherheit gespeichert.") });
    } catch (error) {
      setMessage({ ok: false, text: saveErrorText(error, getLocale()) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sk-page" data-testid="command-safety">
      <CommandSafetyGateForm value={draft} onChange={(next) => setDraft({ ...draft, ...next })} disabled={busy} />
      {draft.guardRules.length || draft.customGuardRules.length ? (
        <GuardRulesCard draft={draft} busy={busy} onToggle={setRules} />
      ) : null}
      <CommandWorkspaces workspaces={saved.workspaces} onEdit={setEditing} />
      <ChangeSummary changes={commandSafetyChanges(saved, draft, locale)} testId="command-changes"
        title={t(locale, "Changes for the platform and every inheriting Workspace", "Änderungen für die Plattform und alle Arbeitsbereiche, die sie übernehmen")} />
      <GateProblems issues={issues} />
      {message ? <p className={message.ok ? "admin-panel__success" : "sk-err"} role={message.ok ? "status" : "alert"}>{message.text}</p> : null}
      <div className="sk-row sk-row--end">
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="command-save"
          disabled={busy || !changed || issues.length > 0} onClick={() => void save()}>
          {busy ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Save command safety", "Befehlssicherheit speichern")}
        </button>
      </div>
      {editing ? (
        <CommandSafetyWorkspaceDrawer workspace={editing} platform={saved} onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); void load(); }} />
      ) : null}
    </div>
  );
}

// The Workspace's stored mode and values, read once per path; a Workspace without values starts from the platform's.
function useWorkspaceGate(path: string, platform: GateSettings) {
  const [mode, setMode] = useState<"inherit" | "override" | null>(null);
  const [settings, setSettings] = useState<GateSettings | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    readJson<{ mode?: string; settings?: unknown }>(path)
      .then((answer) => {
        if (cancelled) return;
        setMode(answer.mode === "override" ? "override" : "inherit");
        setSettings(readGate(answer.settings) ?? platform);
      })
      .catch(() => {
        if (!cancelled) setProblem(t(getLocale(), "The Workspace's command safety could not be loaded.", "Die Befehlssicherheit des Arbeitsbereichs konnte nicht geladen werden."));
      });
    return () => { cancelled = true; };
  }, [path, platform]);

  return { mode, setMode, settings, setSettings, problem, setProblem };
}

// A Workspace's gate: inherit the platform, or override with the same form (only differences are stored).
export function CommandSafetyWorkspaceDrawer({ workspace, platform, onClose, onSaved }: {
  workspace: { id: string; name: string };
  platform: GateSettings;
  onClose: () => void;
  onSaved: () => void;
}) {
  const locale = useLocale();
  const path = `${PATH}/workspaces/${encodeURIComponent(workspace.id)}`;
  const { mode, setMode, settings, setSettings, problem, setProblem } = useWorkspaceGate(path, platform);
  const [busy, setBusy] = useState(false);

  const issues = mode === "override" && settings ? gateIssues(settings, locale) : [];
  const save = async () => {
    setBusy(true);
    try {
      await readJson<unknown>(path, {
        method: "PUT",
        body: JSON.stringify(mode === "override" && settings ? { mode, settings: gatePayload(settings) } : { mode: "inherit" }),
      });
      onSaved();
    } catch (error) {
      setProblem(saveErrorText(error, getLocale()));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SettingsDrawer eyebrow={t(locale, "Command safety · Workspace", "Befehlssicherheit · Arbeitsbereich")} title={workspace.name} size="detail" onClose={onClose}
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="command-workspace-save"
            disabled={busy || !mode || issues.length > 0} onClick={() => void save()}>{t(locale, "Save", "Speichern")}</button>
        </>
      )}>
      <div className="sk-page">
        {problem ? <p className="sk-err" role="alert">{problem}</p> : null}
        {mode ? (
          <OptionCards name={`command-mode-${workspace.id}`} label={t(locale, "Command safety for this Workspace", "Befehlssicherheit für diesen Arbeitsbereich")} value={mode}
            onChange={(next) => { setMode(next); if (next === "override" && !settings) setSettings(platform); }}
            options={[
              { value: "inherit", title: t(locale, "Inherit platform", "Plattform übernehmen"),
                desc: t(locale, "The platform's checks, scores and lists apply.", "Es gelten die Prüfungen, Punktzahlen und Listen der Plattform.") },
              { value: "override", title: t(locale, "Override", "Eigene Werte"),
                desc: t(locale, "This Workspace uses its own values; only the differences are stored.",
                  "Dieser Arbeitsbereich verwendet eigene Werte; gespeichert werden nur die Abweichungen.") },
            ]} />
        ) : <p className="sk-hint" role="status">{t(locale, "Loading…", "Wird geladen…")}</p>}
        {mode === "override" && settings ? <CommandSafetyGateForm value={settings} onChange={setSettings} disabled={busy} /> : null}
        {mode === "override" && settings ? (
          <ChangeSummary changes={gateChanges(platform, settings, locale)} title={t(locale, "Differences from the platform", "Abweichungen von der Plattform")}
            testId="command-workspace-changes" />
        ) : null}
        <GateProblems issues={issues} />
      </div>
    </SettingsDrawer>
  );
}
