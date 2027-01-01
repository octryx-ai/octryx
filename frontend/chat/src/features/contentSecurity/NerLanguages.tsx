import { useState } from "react";

import { useLocale } from "../../i18n/index";
import { readJson } from "../format/adminPanelHelpers";
import { handlingText } from "./contentHandlingGerman";
import { NER_COST_NOTE, languageName, languagesProblem, readNer, sameLanguages } from "./nerLanguagesModel";
import type { NerSetting } from "./nerLanguagesModel";
import { SaveMessage } from "./SaveMessage";
import type { SaveOutcome } from "./SaveMessage";

type Kind = { kind: string; action: string; isDefault: boolean };

// The languages person names and places are found in: only the models this instance loaded are offered.
export function NerLanguages({ path, ner, kinds, canEdit, onSaved }: {
  path: string; ner: NerSetting; kinds: Kind[]; canEdit: boolean; onSaved: (ner: NerSetting) => void;
}) {
  const locale = useLocale();
  const [chosen, setChosen] = useState<string[]>(ner.languages);
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<SaveOutcome>(null);
  const problem = languagesProblem(chosen, kinds, locale);
  const toggle = (code: string) =>
    setChosen((before) => (before.includes(code) ? before.filter((item) => item !== code) : [...before, code]));

  const save = async () => {
    setSaving(true);
    setOutcome(null);
    try {
      const saved = await readJson<{ languages?: unknown }>(`${path}/ner-languages`, {
        method: "PUT", body: JSON.stringify({ languages: chosen }),
      });
      const languages = readNer({ installed: ner.installed, languages: saved?.languages }).languages;
      onSaved({ ...ner, languages });
      setChosen(languages);
      setOutcome({ ok: true });
    } catch (error) {
      setOutcome({ ok: false, error });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div data-testid="content-handling-ner">
      <span className="workspace-classification__heading">{handlingText(locale, "Person names and places")}</span>
      <p className="admin-panel__hint">
        {handlingText(locale, "Found by named-entity recognition in the languages chosen here; they act only once a language is chosen.")}
      </p>
      <p className="admin-panel__hint" data-testid="content-handling-ner-cost">{handlingText(locale, NER_COST_NOTE)}</p>
      <fieldset disabled={!canEdit || saving} aria-label={handlingText(locale, "Named-entity languages")}>
        {ner.installed.map((code) => (
          <label key={code} className="admin-panel__checkbox">
            <input type="checkbox" checked={chosen.includes(code)} data-testid={`content-handling-ner-${code}`}
              onChange={() => toggle(code)} />
            {" "}{languageName(code, locale)}
          </label>
        ))}
      </fieldset>
      {canEdit ? (
        <button type="button" className="admin-panel__action-btn" data-testid="content-handling-ner-save"
          disabled={saving || problem !== null || sameLanguages(chosen, ner.languages)} onClick={() => { void save(); }}>
          {handlingText(locale, saving ? "Saving…" : "Save languages")}
        </button>
      ) : null}
      {problem ? <p className="admin-panel__hint" data-testid="content-handling-ner-problem">{problem}</p> : null}
      <SaveMessage outcome={outcome} testId="content-handling-ner-message" />
    </div>
  );
}
