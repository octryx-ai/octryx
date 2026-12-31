import { useEffect, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";

const PATH = "/api/v1/workflow-runs/limits";
type Ceiling = {
  loop_ceiling: number;
  max_loop_ceiling: number;
  editable: boolean;
};

// The stored ceiling, the number being edited and the outcome of the last load or save.
function useWorkflowRunCeiling() {
  const [ceiling, setCeiling] = useState<Ceiling | null>(null);
  const [draft, setDraft] = useState("");
  const [message, setMessage] = useState<[english: string, german: string] | null>(null);

  useEffect(() => {
    let active = true;
    readJson<Ceiling>(PATH)
      .then((payload) => {
        if (!active) return;
        setCeiling(payload);
        setDraft(String(payload.loop_ceiling));
      })
      .catch(() => active && setMessage(["The setting could not be loaded.", "Die Einstellung konnte nicht geladen werden."]));
    return () => {
      active = false;
    };
  }, []);

  const save = async () => {
    try {
      const saved = await readJson<Ceiling>(PATH, {
        method: "PUT",
        body: JSON.stringify({ loop_ceiling: Number(draft) }),
      });
      setCeiling(saved);
      setDraft(String(saved.loop_ceiling));
      setMessage(["Saved.", "Gespeichert."]);
    } catch (error) {
      setMessage(
        error instanceof Error
          ? [error.message, error.message]
          : ["The setting could not be saved.", "Die Einstellung konnte nicht gespeichert werden."],
      );
    }
  };

  return { ceiling, draft, setDraft, message, save };
}

// On Runtime → Limits & budgets: the highest iteration limit any workflow run
// loop may have. A workflow version sets each loop's n, a Work item may override it; this ceiling caps both, and
// "continue with more iterations" on a paused run stays under it. Only a platform admin changes it.
export function WorkflowRunCeilingField() {
  const locale = useLocale();
  const { ceiling, draft, setDraft, message, save } = useWorkflowRunCeiling();

  return (
    <fieldset
      className="admin-panel__card"
      disabled={!ceiling?.editable}
      data-testid="workflow-run-ceiling"
    >
      <legend className="admin-panel__section-header">
        {text(locale, "Workflow run loops", "Schleifen in Workflow-Ausführungen")}
      </legend>
      <label className="admin-panel__field">
        <span>{text(locale, "Platform ceiling (iterations per loop)", "Obergrenze der Plattform (Durchläufe pro Schleife)")}</span>
        <input
          className="admin-panel__input"
          type="number"
          min={1}
          max={ceiling?.max_loop_ceiling ?? 1}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
      </label>
      <button
        type="button"
        className="admin-panel__action-btn"
        onClick={() => void save()}
      >
        {text(locale, "Save ceiling", "Obergrenze speichern")}
      </button>
      {message ? (
        <p className="admin-panel__hint" role="status">
          {text(locale, ...message)}
        </p>
      ) : null}
    </fieldset>
  );
}
