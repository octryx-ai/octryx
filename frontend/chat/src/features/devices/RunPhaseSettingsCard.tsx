import { useCallback, useEffect, useState, type ReactNode } from "react";

import { loadDeviceRunsPolicy, saveDeviceRunsPolicy } from "./devicesApi";
import {
  MAX_BROWSER_PHASES,
  MAX_PR_SIZE_LIMIT,
  MIN_SOURCES_HIGH,
  MIN_SOURCES_LOW,
  browserPhaseProblem,
  browserPhasesPatch,
  checkAttemptsPatch,
  minSourcesValue,
  prSizeLimitPatch,
  prSizeLimitValue,
  readRunPhaseSettings,
  researchMinSourcesPatch,
  researchPhasesPatch,
  runPhaseSaveError,
  type RunPhaseSettings,
} from "./runPhaseSettingsModel";
import { useDeviceSettingsText } from "./deviceSettingsText";
import { runPhaseHints } from "./runPhaseHints";
import "../settingsKit/settingsKit.css";
import "./devices.css";

function useRunPhaseSettings(projectId: string) {
  const [settings, setSettings] = useState<RunPhaseSettings | null>(null);
  const [loadProblem, setLoadProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSettings(readRunPhaseSettings(await loadDeviceRunsPolicy(projectId)));
      setLoadProblem(null);
    } catch {
      setLoadProblem("The run settings could not be loaded.");
    }
  }, [projectId]);
  useEffect(() => { void load(); }, [load]);

  /** Saves one patch; the answer is the whole section again. Throws the field's words on a refusal. */
  const save = async (patch: Record<string, unknown>) => {
    try {
      setSettings(readRunPhaseSettings(await saveDeviceRunsPolicy(projectId, patch)));
    } catch (error) {
      throw new Error(runPhaseSaveError(error));
    }
  };
  return { settings, loadProblem, save };
}

// Workspace settings › Coding tools & devices › "Workflow runs on devices": the phases that get a browser of
// their own (`device_runs.browser_phases`), the research phases (`device_runs.research_phases`) and their minimum
// of sources (`device_runs.research_min_sources`), the attempts after failed checks and the pull request size limit
// (`device_runs.pr_size_limit_lines`, over the workflow's). Each field saves on its own with a one-key patch. Code
// conventions come from the code style only (backend services/code_style).
export function RunPhaseSettingsCard({ projectId }: { projectId: string }) {
  const { locale, t, say } = useDeviceSettingsText();
  const { settings, loadProblem, save } = useRunPhaseSettings(projectId);
  if (!settings) return loadProblem ? <p className="sk-err" role="alert">{say(loadProblem)}</p> : null;
  const editable = settings.canEdit && settings.policyValid;
  const researches = settings.researchPhases.length > 0;
  const hints = runPhaseHints(locale, researches);
  const title = t("Workflow runs on devices", "Workflow-Läufe auf Geräten");

  return (
    <section className="admin-panel__card" aria-label={title} data-testid="run-phase-settings">
      <div className="admin-panel__section-header"><span>{title}</span></div>
      {!editable ? <p className="sk-hint">{say("Only the Workspace's admins and owners change these settings.")}</p> : null}
      <PhaseListField testId="browser-phases" label="Browser in phases" example="epic-delivery.implement"
        phases={settings.browserPhases} disabled={!editable} hint={hints.browser}
        empty="No phase: only phases whose workflow asks for a browser get one."
        onSave={(phases) => save(browserPhasesPatch(phases))} />
      <PhaseListField testId="research-phases" label="Research phases" example="spec-writing.draft"
        phases={settings.researchPhases} disabled={!editable} hint={hints.research}
        empty="No phase: no phase has to research on the web."
        onSave={(phases) => save(researchPhasesPatch(phases))} />
      <NumberField id="research-min-sources" label="Minimum sources" count={settings.researchMinSources}
        disabled={!editable} inEffect={researches} hint={hints.minSources}
        saved="Saved. Research phases of runs started from now on need this many sources."
        onSave={(count) => save(researchMinSourcesPatch(count ?? 3))} />
      <NumberField id="check-attempts" label="Attempts after failed checks" count={settings.checkAttempts}
        disabled={!editable} inEffect hint={hints.attempts}
        saved="Saved. Runs use this from their next failed check."
        onSave={(count) => save(checkAttemptsPatch(count ?? 3))} />
      <NumberField id="pr-size-limit" label="Pull request size limit (changed lines)" count={settings.prSizeLimit}
        disabled={!editable} inEffect min={0} max={MAX_PR_SIZE_LIMIT} parse={prSizeLimitValue} hint={hints.prSize}
        saved="Saved. Runs started from now on use this limit."
        onSave={(lines) => save(prSizeLimitPatch(lines))} />
    </section>
  );
}

// The fields take their fixed texts in English and show them in the chosen language.
/** A list of `workflow.phase` keys as removable chips plus an input; each change saves the whole list. */
function PhaseListField({ testId, label, example, hint, empty, phases, disabled, onSave }: {
  testId: string;
  label: string;
  example: string;
  hint: ReactNode;
  empty: string;
  phases: string[];
  disabled: boolean;
  onSave: (phases: string[]) => Promise<void>;
}) {
  const { t, say } = useDeviceSettingsText();
  const [draft, setDraft] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const store = async (next: string[]) => {
    setBusy(true);
    try {
      await onSave(next);
      setProblem(null);
      return true;
    } catch (error) {
      setProblem((error as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const add = async () => {
    const reason = browserPhaseProblem(draft, phases, example);
    if (reason) {
      setProblem(reason);
      return;
    }
    if (await store([...phases, draft.trim()])) setDraft("");
  };

  return (
    <div className="admin-panel__field" data-testid={testId}>
      <span>{say(label)}</span>
      <p className="sk-hint">{hint}</p>
      <PhaseChips phases={phases} empty={say(empty)}disabled={disabled} busy={busy}
        onRemove={(phase) => void store(phases.filter((item) => item !== phase))} />
      {!disabled ? (
        <div className="sk-row">
          <input className="admin-users__toolbar-input" value={draft} placeholder={example}
            aria-label={t(`Add a phase to ${label}`, `Phase zu „${say(label)}“ hinzufügen`)}aria-invalid={problem ? true : undefined} data-testid={`${testId}-input`}
            disabled={busy || phases.length >= MAX_BROWSER_PHASES}
            onChange={(event) => { setDraft(event.target.value); setProblem(null); }}
            onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void add(); } }} />
          <button type="button" className="admin-panel__action-btn" disabled={busy || !draft.trim()}
            data-testid={`${testId}-add`} onClick={() => void add()}>{t("Add", "Hinzufügen")}</button>
        </div>
      ) : null}
      {problem ? <p className="sk-err" role="alert">{say(problem)}</p> : null}
    </div>
  );
}

function PhaseChips({ phases, empty, disabled, busy, onRemove }: {
  phases: string[];
  empty: string;
  disabled: boolean;
  busy: boolean;
  onRemove: (phase: string) => void;
}) {
  const { t } = useDeviceSettingsText();
  return (
    <div className="sk-chips">
      {phases.map((phase) => (
        <span key={phase} className="admin-policy-chip admin-policy-chip--secondary sk-chip-removable">
          <span>{phase}</span>
          {!disabled ? (
            <button type="button" className="sk-chip-remove" aria-label={t(`Remove ${phase}`, `${phase} entfernen`)} disabled={busy}
              onClick={() => onRemove(phase)}>×</button>
          ) : null}
        </span>
      ))}
      {phases.length === 0 ? <span className="sk-muted">{empty}</span> : null}
    </div>
  );
}

/** A whole number of the device_runs section, saved on its own: 1..20 by default (research_min_sources,
 * check_attempts); a field with its own `parse` may be empty (null: the workflow's value). */
function NumberField({ id, label, hint, saved, count, inEffect, disabled, onSave, min = MIN_SOURCES_LOW,
  max = MIN_SOURCES_HIGH, parse = minSourcesValue }: {
  id: string;
  label: string;
  hint: ReactNode;
  saved: string;
  count: number | null;
  inEffect: boolean;
  disabled: boolean;
  onSave: (count: number | null) => Promise<void>;
  min?: number;
  max?: number;
  parse?: (draft: string) => { value: number | null } | { problem: string };
}) {
  const { t, say } = useDeviceSettingsText();
  const shown = count === null ? "" : String(count);
  const [draft, setDraft] = useState(shown);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setDraft(shown); }, [shown]);
  const parsed = parse(draft);
  const changed = draft.trim() !== shown;
  const off = disabled || !inEffect;

  const submit = async () => {
    if ("problem" in parsed) { setMessage({ ok: false, text: parsed.problem }); return; }
    setBusy(true);
    try {
      await onSave(parsed.value);
      setMessage({ ok: true, text: saved });
    } catch (error) {
      setMessage({ ok: false, text: (error as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="admin-panel__field" data-testid={id}>
      <label htmlFor={`${id}-input`}>{say(label)}</label>
      <p className="sk-hint">{hint}</p>
      <div className="sk-row">
        <input id={`${id}-input`} className="admin-users__toolbar-input" type="number" inputMode="numeric"
          min={min} max={max} step={1} value={draft} disabled={off || busy}
          aria-invalid={message && !message.ok ? true : undefined} data-testid={`${id}-input`}
          onChange={(event) => { setDraft(event.target.value); setMessage(null); }}
          onKeyDown={(event) => { if (event.key === "Enter" && changed) { event.preventDefault(); void submit(); } }} />
        {!disabled ? (
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
            data-testid={`${id}-save`} disabled={off || busy || !changed} onClick={() => void submit()}>
            {busy ? t("Saving…", "Wird gespeichert…") : t("Save", "Speichern")}
          </button>
        ) : null}
      </div>
      {message ? <p className={message.ok ? "admin-panel__success" : "sk-err"} role={message.ok ? "status" : "alert"}>{say(message.text)}</p> : null}
    </div>
  );
}
