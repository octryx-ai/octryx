import { useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { OptionCards } from "../settingsKit/SettingsKit";
import "../settingsKit/settingsKit.css";
import { saveOwnEngine } from "./engineApi";
import {
  engineLabel, personalEngineBody, personalOptions, personalValue, readWorkspaceEngines, type WorkspaceEngines,
} from "./engineModel";
import {
  effectiveText, engineLoadProblemText, notAllowedText, personalOptionText, personalSaveErrors, type EngineSaveFailure,
} from "./engineText";
import { useWorkspaceEngines } from "./useWorkspaceEngines";
import "./engines.css";

type SaveAnswer = { value: WorkspaceEngines } | { failure: EngineSaveFailure };

async function saveChoice(projectId: string, engine: string): Promise<SaveAnswer> {
  try {
    const result = await saveOwnEngine(projectId, personalEngineBody(engine));
    if (!result.ok) return { failure: { kind: "refused", status: result.status, body: result.body } };
    const value = readWorkspaceEngines(result.body);
    return value ? { value } : { failure: { kind: "unreadable" } };
  } catch {
    return { failure: { kind: "unreachable" } };
  }
}

/** The person's own choice among the Workspace's allowed engines. */
function PersonalEngineChoice({ projectId, answer, onSaved }: {
  projectId: string;
  answer: WorkspaceEngines;
  onSaved: (next: WorkspaceEngines) => void;
}) {
  const locale = useLocale();
  const [failure, setFailure] = useState<EngineSaveFailure | null>(null);
  const [savedEngine, setSavedEngine] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const notice = notAllowedText(locale, answer.effective);
  const errors = failure ? personalSaveErrors(locale, failure) : {};

  const choose = async (engine: string) => {
    setBusy(true);
    setFailure(null);
    setSavedEngine(null);
    const result = await saveChoice(projectId, engine);
    if ("value" in result) {
      onSaved(result.value);
      setSavedEngine(result.value.effective.engine);
    } else setFailure(result.failure);
    setBusy(false);
  };

  return (
    <div className="engine-personal" data-testid="engine-personal">
      {notice ? <p className="engine-notice" role="status" data-testid="engine-not-allowed">{notice}</p> : null}
      <OptionCards name={`engine-me-${projectId}`} label={text(locale, "Your coding engine", "Ihre Coding-Engine")}
        value={personalValue(answer.effective)} disabled={busy}
        options={personalOptions(answer.effective, answer.engines).map((option) => ({
          value: option.value,
          ...personalOptionText(locale, option, answer.effective),
          disabled: option.disabled,
        }))}
        onChange={(next) => void choose(next)} />
      {errors.engine ? <p className="sk-err" role="alert" data-testid="engine-personal-error">{errors.engine}</p> : null}
      {errors.general ? <p className="sk-err" role="alert">{errors.general}</p> : null}
      {savedEngine ? (
        <p className="admin-panel__success" role="status">
          {text(locale, `Saved. Your next session uses ${engineLabel(savedEngine)}.`,
            `Gespeichert. Ihre nächste Sitzung verwendet ${engineLabel(savedEngine)}.`)}
        </p>
      ) : null}
    </div>
  );
}

/** My settings › Profile › Your coding engine: per Workspace in focus. */
export function PersonalEngineCard({ projectId, workspaceName }: { projectId: string; workspaceName: string }) {
  const locale = useLocale();
  const { answer, setAnswer, problem } = useWorkspaceEngines(projectId);
  const title = text(locale, "Your coding engine", "Ihre Coding-Engine");
  const where = workspaceName ? `in ${workspaceName}` : text(locale, "in this Workspace", "in diesem Arbeitsbereich");
  return (
    <section className="admin-panel__card" aria-label={title} data-testid="personal-engine">
      <div className="admin-panel__section-header"><span>{title}</span></div>
      {!projectId ? (
        <p className="sk-hint">
          {text(locale, "Choose a Workspace in the switch at the top to set your coding engine there.",
            "Wählen Sie oben in der Auswahl einen Arbeitsbereich, um dort Ihre Coding-Engine festzulegen.")}
        </p>
      ) : null}
      {problem ? <p className="sk-err" role="alert">{engineLoadProblemText(problem, locale)}</p> : null}
      {answer ? (
        <>
          <p className="sk-hint">
            {text(locale,
              `What your coding sessions run on ${where}. You can choose among the engines this Workspace allows.`,
              `Worauf Ihre Coding-Sitzungen ${where} laufen. Sie können unter den Engines wählen, die dieser Arbeitsbereich erlaubt.`)}
          </p>
          <PersonalEngineChoice projectId={projectId} answer={answer} onSaved={setAnswer} />
          <p className="sk-muted" data-testid="engine-effective">{effectiveText(locale, answer.effective)}</p>
        </>
      ) : null}
    </section>
  );
}
