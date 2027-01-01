import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { cardText } from "../dataClassification/classificationGerman";
import { OptionCards } from "../settingsKit/SettingsKit";
import "../settingsKit/settingsKit.css";
import { loadPlatformEngine, savePlatformEngine, saveWorkspaceEngines, type SaveResult } from "./engineApi";
import {
  ENGINES, allowedProblem, engineLabel, readPlatformEngine, readWorkspaceEngines, sameDraft, toggleAllowed,
  workspaceDefaultOptions, workspaceDraftOf, workspaceEnginesBody,
  type EngineErrors, type PlatformEngine, type WorkspaceDraft, type WorkspaceEngines,
} from "./engineModel";
import {
  allowedProblemText, defaultOptionText, effectiveText, engineDescription, engineFailureErrors, engineLoadProblemText,
  platformHintText, type EngineLoadProblem, type EngineSaveFailure,
} from "./engineText";
import { useWorkspaceEngines } from "./useWorkspaceEngines";
import "./engines.css";
import { SEAT_CARD_LABEL, seatCardHref } from "../agents/agentsFocus";

// Coding engine: Claude Code or Codex. The platform admin sets the default, a Workspace's admins
// decide which engines are allowed there and the Workspace default, and each person chooses among the allowed ones
// (PersonalEngineCard). Every change is audited on the server.

type SaveAnswer<T> = { value: T } | { failure: EngineSaveFailure };

/** Runs a save and turns its answer into the new state or the reason it was not saved. */
async function runSave<T>(request: () => Promise<SaveResult>, read: (body: unknown) => T | null): Promise<SaveAnswer<T>> {
  try {
    const result = await request();
    if (!result.ok) return { failure: { kind: "refused", status: result.status, body: result.body } };
    const value = read(result.body);
    return value ? { value } : { failure: { kind: "unreadable" } };
  } catch {
    return { failure: { kind: "unreachable" } };
  }
}

function Feedback({ errors, saved }: { errors: EngineErrors; saved: string | null }) {
  return (
    <>
      {errors.general ? <p className="sk-err" role="alert">{errors.general}</p> : null}
      {saved ? <p className="admin-panel__success" role="status">{saved}</p> : null}
    </>
  );
}

function DraftActions({ busy, disabled, saveTestId, onDiscard, onSave }: {
  busy: boolean; disabled: boolean; saveTestId: string; onDiscard: () => void; onSave: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="sk-row sk-row--end">
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onDiscard}>{text(locale, "Discard", "Verwerfen")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={disabled}
        data-testid={saveTestId} onClick={onSave}>
        {busy ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save", "Speichern")}
      </button>
    </div>
  );
}

// ---- Platform -----------------------------------------------------------------------------------------------------

function usePlatformEngine() {
  const [answer, setAnswer] = useState<PlatformEngine | null>(null);
  const [draft, setDraft] = useState("");
  const [problem, setProblem] = useState<EngineLoadProblem | null>(null);
  const [failure, setFailure] = useState<EngineSaveFailure | null>(null);
  const [savedEngine, setSavedEngine] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let current = true;
    loadPlatformEngine().then((payload) => {
      if (!current) return;
      const read = readPlatformEngine(payload);
      if (read) { setAnswer(read); setDraft(read.default); } else setProblem("unreadable");
    }).catch(() => { if (current) setProblem("unavailable"); });
    return () => { current = false; };
  }, []);

  const edit = (next: string) => { setDraft(next); setFailure(null); setSavedEngine(null); };
  const discard = () => { if (answer) setDraft(answer.default); setFailure(null); };
  const save = async () => {
    setBusy(true);
    setFailure(null);
    setSavedEngine(null);
    const result = await runSave(() => savePlatformEngine({ default: draft }), readPlatformEngine);
    if ("value" in result) {
      setAnswer(result.value);
      setDraft(result.value.default);
      setSavedEngine(result.value.default);
    } else setFailure(result.failure);
    setBusy(false);
  };
  return { answer, draft, problem, failure, savedEngine, busy, edit, discard, save };
}

/** Admin › Models › Defaults › Coding engine: the platform default (platform admins). */
export function PlatformEngineCard() {
  const locale = useLocale();
  const { answer, draft, problem, failure, savedEngine, busy, edit, discard, save } = usePlatformEngine();

  if (problem) return <section className="admin-panel__card"><p className="sk-err" role="alert">{engineLoadProblemText(problem, locale)}</p></section>;
  if (!answer) return null;

  const title = text(locale, "Coding engine", "Coding-Engine");
  const errors = failure ? engineFailureErrors(locale, failure, "platform") : {};
  const saved = savedEngine === null ? null
    : text(locale, `Saved. New sessions use ${engineLabel(savedEngine)} unless a Workspace or person chooses otherwise.`,
      `Gespeichert. Neue Sitzungen verwenden ${engineLabel(savedEngine)}, sofern ein Arbeitsbereich oder eine Person nichts anderes wählt.`);
  return (
    <section className="admin-panel__card" aria-label={title} data-testid="platform-engine">
      <div className="admin-panel__section-header"><span>{title}</span></div>
      <p className="sk-hint">{text(locale,
        "Default coding engine for new sessions. Workspaces can override this and limit which engines their members may use.",
        "Standard-Coding-Engine für neue Sitzungen. Arbeitsbereiche können davon abweichen und einschränken, welche Engines ihre Mitglieder verwenden dürfen.")}</p>
      <OptionCards name="platform-engine" value={draft} disabled={!answer.canEdit || busy}
        label={text(locale, "Default coding engine for new sessions", "Standard-Coding-Engine für neue Sitzungen")}
        options={answer.engines.map((engine) => ({ value: engine, title: engineLabel(engine), desc: engineDescription(engine, locale) }))}
        onChange={edit} />
      {errors.default ? <p className="sk-err" role="alert" data-testid="platform-engine-error">{errors.default}</p> : null}
      {answer.canEdit ? null : <p className="sk-muted">{text(locale, "Read-only: only platform admins can change it.",
        "Schreibgeschützt: Nur Plattform-Admins können dies ändern.")}</p>}
      {answer.canEdit && draft !== answer.default ? (
        <DraftActions busy={busy} disabled={busy} saveTestId="platform-engine-save" onDiscard={discard} onSave={() => void save()} />
      ) : null}
      <Feedback errors={errors} saved={saved} />
    </section>
  );
}

// ---- Workspace ----------------------------------------------------------------------------------------------------

function CodexSeatPointer({ projectId }: { projectId: string }) {
  const locale = useLocale();
  return (
    <p className="sk-muted" data-testid="engine-codex-seat-pointer">
      {text(locale, "Codex with your own ChatGPT subscription has its own switch under",
        "Codex mit eigenem ChatGPT-Abonnement hat einen eigenen Schalter unter")}{" "}
      <a className="sk-link" href={seatCardHref(projectId)} data-testid="engine-codex-seat-link">{text(locale, "Agents", "Agenten")} › {cardText(locale, SEAT_CARD_LABEL)}</a>.</p>
  );
}

function AllowedEngines({ draft, engines, disabled, error, onChange }: {
  draft: WorkspaceDraft; engines: string[]; disabled: boolean; error: string | null; onChange: (next: WorkspaceDraft) => void;
}) {
  const locale = useLocale();
  return (
    <>
      <fieldset className="engine-allowed" disabled={disabled}>
        <legend>{text(locale, "Allowed engines", "Erlaubte Engines")}</legend>
        {(engines.length ? engines : ENGINES).map((engine) => (
          <label key={engine} className="admin-panel__checkbox">
            <input type="checkbox" checked={draft.allowed.includes(engine)} data-testid={`engine-allow-${engine}`}
              aria-invalid={error ? true : undefined}
              onChange={(event) => onChange(toggleAllowed(draft, engine, event.target.checked, engines))} />
            {engineLabel(engine)}
          </label>
        ))}
      </fieldset>
      {error ? <p className="sk-err" role="alert" data-testid="engine-allowed-error">{error}</p> : null}
    </>
  );
}

function DefaultEngine({ draft, answer, disabled, error, onChange }: {
  draft: WorkspaceDraft; answer: WorkspaceEngines; disabled: boolean; error?: string; onChange: (next: WorkspaceDraft) => void;
}) {
  const locale = useLocale();
  const { platformDefault } = answer.effective;
  const hint = platformHintText(locale, draft.allowed, platformDefault, answer.engines);
  return (
    <>
      <label className="admin-panel__field engine-default">
        <span>{text(locale, "Default for this Workspace", "Standard für diesen Arbeitsbereich")}</span>
        <select className="admin-panel__input" value={draft.default} disabled={disabled} data-testid="engine-default"
          aria-invalid={error ? true : undefined}
          onChange={(event) => onChange({ ...draft, default: event.target.value })}>
          {workspaceDefaultOptions(draft.allowed, platformDefault, answer.engines).map((option) => (
            <option key={option.value} value={option.value}>{defaultOptionText(locale, option, platformDefault)}</option>
          ))}
        </select>
      </label>
      {hint && !draft.default ? <p className="sk-muted">{hint}</p> : null}
      {error ? <p className="sk-err" role="alert" data-testid="engine-default-error">{error}</p> : null}
    </>
  );
}

function useWorkspaceEngineDraft(projectId: string) {
  const { answer, setAnswer, problem } = useWorkspaceEngines(projectId);
  const [draft, setDraft] = useState<WorkspaceDraft | null>(null);
  const [failure, setFailure] = useState<EngineSaveFailure | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => { setDraft(answer ? workspaceDraftOf(answer) : null); }, [answer]);

  const edit = (next: WorkspaceDraft) => { setDraft(next); setFailure(null); setSaved(false); };
  const save = async (next: WorkspaceDraft) => {
    setBusy(true);
    setFailure(null);
    setSaved(false);
    const result = await runSave(() => saveWorkspaceEngines(projectId, workspaceEnginesBody(next)), readWorkspaceEngines);
    if ("value" in result) {
      setAnswer(result.value);
      setSaved(true);
    } else setFailure(result.failure);
    setBusy(false);
  };
  return { answer, problem, draft, failure, saved, busy, edit, save };
}

/** Workspace settings › Coding tools & devices › Coding engine: allowed engines and the Workspace default. */
export function WorkspaceEngineCard({ projectId }: { projectId: string }) {
  const locale = useLocale();
  const { answer, problem, draft, failure, saved, busy, edit, save } = useWorkspaceEngineDraft(projectId);

  if (problem) return <section className="admin-panel__card"><p className="sk-err" role="alert">{engineLoadProblemText(problem, locale)}</p></section>;
  if (!answer || !draft) return null;

  const title = text(locale, "Coding engine", "Coding-Engine");
  const editable = answer.canEdit && !busy;
  const changed = !sameDraft(draft, workspaceDraftOf(answer));
  const errors = failure ? engineFailureErrors(locale, failure, "workspace") : {};
  return (
    <section className="admin-panel__card" aria-label={title} data-testid="workspace-engines">
      <div className="admin-panel__section-header"><span>{title}</span></div>
      <p className="sk-hint">{text(locale,
        "Which coding engines members may use in this Workspace, and the one they get without a choice of their own.",
        "Welche Coding-Engines Mitglieder in diesem Arbeitsbereich verwenden dürfen und welche sie ohne eigene Auswahl erhalten.")}</p>
      <AllowedEngines draft={draft} engines={answer.engines} disabled={!editable} onChange={edit}
        error={allowedProblemText(locale, draft.allowed) ?? errors.allowed ?? null} />
      <DefaultEngine draft={draft} answer={answer} disabled={!editable} error={errors.default} onChange={edit} />
      {answer.canEdit && changed ? (
        <DraftActions busy={busy} disabled={busy || Boolean(allowedProblem(draft.allowed))} saveTestId="engine-save"
          onDiscard={() => edit(workspaceDraftOf(answer))} onSave={() => void save(draft)} />
      ) : null}
      <Feedback errors={errors} saved={saved ? text(locale, "Saved. New sessions in this Workspace follow it; running sessions keep their engine.",
        "Gespeichert. Neue Sitzungen in diesem Arbeitsbereich folgen der Einstellung; laufende behalten ihre Engine.") : null} />
      <CodexSeatPointer projectId={projectId} />
      <p className="sk-muted" data-testid="engine-workspace-source">
        {effectiveText(locale, answer.effective)}. {answer.source === "default" ? text(locale, "Default setting.", "Standardeinstellung.")
          : text(locale, "Set for this Workspace.", "Für diesen Arbeitsbereich festgelegt.")}
        {answer.canEdit ? "" : text(locale, " Read-only: Workspace admins and owners can change it; choose your own under My settings › Profile.",
          " Schreibgeschützt: Admins und Eigentümer des Arbeitsbereichs können dies ändern; Ihre eigene Engine wählen Sie unter Meine Einstellungen › Profil.")}
      </p>
    </section>
  );
}
