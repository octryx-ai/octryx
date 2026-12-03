import { useState } from "react";

import { readJson } from "../../utils/adminPanelHelpers";
import { NER_COST_NOTE, languageName, languagesProblem, readNer, sameLanguages } from "./nerLanguagesModel";
import type { NerSetting } from "./nerLanguagesModel";
import { contentHandlingSaveErrorText } from "./workspaceContentHandlingModel";

type Kind = { kind: string; action: string; isDefault: boolean };

// The languages person names and places are found in: only the models this instance loaded are offered.
export function NerLanguages({ path, ner, kinds, canEdit, onSaved }: {
  path: string; ner: NerSetting; kinds: Kind[]; canEdit: boolean; onSaved: (ner: NerSetting) => void;
}) {
  const [chosen, setChosen] = useState<string[]>(ner.languages);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const problem = languagesProblem(chosen, kinds);
  const toggle = (code: string) =>
    setChosen((before) => (before.includes(code) ? before.filter((item) => item !== code) : [...before, code]));

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const saved = await readJson<{ languages?: unknown }>(`${path}/ner-languages`, {
        method: "PUT", body: JSON.stringify({ languages: chosen }),
      });
      const languages = readNer({ installed: ner.installed, languages: saved?.languages }).languages;
      onSaved({ ...ner, languages });
      setChosen(languages);
      setMessage({ ok: true, text: "Saved." });
    } catch (error) {
      setMessage({ ok: false, text: contentHandlingSaveErrorText(error) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div data-testid="content-handling-ner">
      <span className="workspace-classification__heading">Person names and places</span>
      <p className="admin-panel__hint">
        Found by named-entity recognition in the languages chosen here; they act only once a language is chosen.
      </p>
      <p className="admin-panel__hint" data-testid="content-handling-ner-cost">{NER_COST_NOTE}</p>
      <fieldset disabled={!canEdit || saving} aria-label="Named-entity languages">
        {ner.installed.map((code) => (
          <label key={code} className="admin-panel__checkbox">
            <input type="checkbox" checked={chosen.includes(code)} data-testid={`content-handling-ner-${code}`}
              onChange={() => toggle(code)} />
            {" "}{languageName(code)}
          </label>
        ))}
      </fieldset>
      {canEdit ? (
        <button type="button" className="admin-panel__action-btn" data-testid="content-handling-ner-save"
          disabled={saving || problem !== null || sameLanguages(chosen, ner.languages)} onClick={() => { void save(); }}>
          {saving ? "Saving…" : "Save languages"}
        </button>
      ) : null}
      {problem ? <p className="admin-panel__hint" data-testid="content-handling-ner-problem">{problem}</p> : null}
      {message ? (
        <p className={message.ok ? "admin-panel__success" : "work-area__error"} role={message.ok ? "status" : "alert"}
          data-testid="content-handling-ner-message">{message.text}</p>
      ) : null}
    </div>
  );
}
